import time
import sys
import binascii
from smartcard.CardMonitoring import CardMonitor, CardObserver
from smartcard.util import toHexString, toBytes

from tlv_parser import parse_tlv, find_tag_in_list
from emv_constants import EMV_AIDS

# Commands to select Payment System Environment (PSE)
SELECT_PPSE = [0x00, 0xA4, 0x04, 0x00, 0x0E, 0x32, 0x50, 0x41, 0x59, 0x2E, 0x53, 0x59, 0x53, 0x2E, 0x44, 0x44, 0x46, 0x30, 0x31, 0x00] # 2PAY.SYS.DDF01 (Contactless)
SELECT_PSE  = [0x00, 0xA4, 0x04, 0x00, 0x0E, 0x31, 0x50, 0x41, 0x59, 0x2E, 0x53, 0x59, 0x53, 0x2E, 0x44, 0x44, 0x46, 0x30, 0x31, 0x00] # 1PAY.SYS.DDF01 (Contact)

def send_apdu(connection, apdu, name="Command"):
    """Send an APDU and print the response."""
    print(f"\n>> Sending {name}: {toHexString(apdu)}")
    try:
        data, sw1, sw2 = connection.transmit(apdu)
        hex_data = toHexString(data).replace(" ", "")
        print(f"<< Response (SW1={sw1:02X}, SW2={sw2:02X}): {hex_data}")
        return hex_data, sw1, sw2
    except Exception as e:
        print(f"Error transmitting APDU: {e}")
        return "", 0, 0

def extract_track2_data(track2_hex):
    """Extract PAN and Expiry from Track 2 Equivalent Data (Tag 57)."""
    track2_str = track2_hex.upper()
    if 'D' in track2_str:
        parts = track2_str.split('D')
        pan = parts[0]
        expiry = parts[1][:4] if len(parts[1]) >= 4 else "Unknown"
        return pan, expiry
    return None, None

def construct_pdol(select_response_tlvs):
    """Dynamically construct the PDOL payload for the GPO command."""
    pdol_tlv = find_tag_in_list(select_response_tlvs, "9F38")
    if not pdol_tlv:
        return [0x83, 0x00] # No PDOL requested
        
    pdol_hex = pdol_tlv.value
    pdol_bytes = bytearray.fromhex(pdol_hex)
    
    payload = bytearray()
    i = 0
    while i < len(pdol_bytes):
        # Read Tag
        tag_start = i
        if (pdol_bytes[i] & 0x1F) == 0x1F: # Multi-byte tag
            i += 1
            while i < len(pdol_bytes) and (pdol_bytes[i] & 0x80) != 0:
                i += 1
            i += 1
        else:
            i += 1
            
        tag_hex = pdol_bytes[tag_start:i].hex().upper()
        
        if i >= len(pdol_bytes):
            break
            
        # Read Length
        length = pdol_bytes[i]
        i += 1
        
        # Add values based on Tag
        if tag_hex == "9F66": # Terminal Transaction Qualifiers (TTQ) - Visa
            val = bytearray([0x38, 0x00, 0x00, 0x00])[:length]
            val.extend(b'\x00' * (length - len(val)))
            payload.extend(val)
        elif tag_hex == "5F2A": # Transaction Currency Code (0840 = USD, 0356 = INR)
            val = bytearray([0x03, 0x56])[:length]
            val.extend(b'\x00' * (length - len(val)))
            payload.extend(val)
        elif tag_hex == "9A": # Transaction Date (YYMMDD)
            val = bytearray([0x26, 0x05, 0x02])[:length] # Hardcoded 26-05-02
            val.extend(b'\x00' * (length - len(val)))
            payload.extend(val)
        elif tag_hex == "9F40": # Additional Terminal Capabilities (RuPay/Mastercard)
            val = bytearray([0xFF, 0x80, 0xF0, 0xF3, 0xFF])[:length]
            val.extend(b'\x00' * (length - len(val)))
            payload.extend(val)
        elif tag_hex == "9F33": # Terminal Capabilities
            val = bytearray([0xE0, 0xF8, 0xE8])[:length]
            val.extend(b'\x00' * (length - len(val)))
            payload.extend(val)
        elif tag_hex == "9F09": # Application Version Number
            val = bytearray([0x00, 0x02])[:length]
            val.extend(b'\x00' * (length - len(val)))
            payload.extend(val)
        elif tag_hex == "9F1A": # Terminal Country Code
            val = bytearray([0x03, 0x56])[:length]
            val.extend(b'\x00' * (length - len(val)))
            payload.extend(val)
        elif tag_hex == "9F21": # Transaction Time (HHMMSS)
            val = bytearray([0x12, 0x00, 0x00])[:length]
            val.extend(b'\x00' * (length - len(val)))
            payload.extend(val)
        elif tag_hex == "9F15": # Merchant Category Code
            val = bytearray([0x78, 0x32])[:length]
            val.extend(b'\x00' * (length - len(val)))
            payload.extend(val)
        elif tag_hex == "9F6C": # Card Transaction Qualifiers (CTQ)
            val = bytearray([0x00, 0x00])[:length]
            val.extend(b'\x00' * (length - len(val)))
            payload.extend(val)
        elif tag_hex in ["9F02", "9F03"]: # Amount Authorized / Amount Other
            # Just fill with 00s for offline
            payload.extend(b'\x00' * length)
        else:
            # Default to all zeros for unknown tags (e.g. 95 TVR, 9F37 UN)
            payload.extend(b'\x00' * length)
            
    # Format: 83 <Len> <Payload>
    res = bytearray([0x83, len(payload)]) + payload
    return list(res)

class EMVCardObserver(CardObserver):
    """Observer that triggers the EMV flow when a card is inserted."""
    def update(self, observable, actions):
        (addedcards, removedcards) = actions
        
        for card in addedcards:
            print("\n--- Card Detected ---")
            self.process_card(card)
            
        for card in removedcards:
            print("\n--- Card Removed ---")
            print("Waiting for a card to be tapped... (Press Ctrl+C to stop)")

    def process_card(self, card):
        card_data = extract_card_data(card)
        if card_data:
            print("\n=============================")
            print("      EXTRACTED DATA         ")
            print("=============================")
            print(f"Cardholder Name : {card_data.get('Name', 'Not Found')}")
            print(f"Card Number     : {card_data.get('PAN', 'Not Found')}")
            print(f"Expiry Date     : {card_data.get('Expiry', 'Not Found')}")
            print(f"Scheme          : {card_data.get('Scheme', 'Unknown')}")
            print("=============================")


def extract_card_data(card):
    card_data = {
        "PAN": "Not Found",
        "Expiry": "Not Found",
        "Name": "Not Found",
        "Scheme": "Unknown"
    }

    try:
        connection = card.createConnection()
        connection.connect()

        # 2. Select PPSE (Contactless) or PSE (Contact)
        aid = None
        resp_hex, sw1, sw2 = send_apdu(connection, SELECT_PPSE, "SELECT PPSE (2PAY.SYS.DDF01)")
        
        if sw1 == 0x6A and sw2 == 0x82:
            print("PPSE not found. Trying Contact PSE (1PAY.SYS.DDF01)...")
            resp_hex, sw1, sw2 = send_apdu(connection, SELECT_PSE, "SELECT PSE (1PAY.SYS.DDF01)")

        if sw1 == 0x90 and sw2 == 0x00:
            # Parse PSE Response to find AID
            tlvs = parse_tlv(resp_hex)
            aid_tlv = find_tag_in_list(tlvs, "4F") # AID Tag
            if aid_tlv:
                aid = aid_tlv.value
        
        # If PSE failed entirely, fallback to direct AID selection
        if not aid:
            print("Could not find AID via PSE. Attempting Direct Selection of known schemes...")
            known_aids = [
                "A0000000031010", # Visa
                "A0000000041010", # Mastercard
                "A0000005241010", # RuPay Domestic
                "A0000001523010"  # RuPay International
            ]
            for test_aid in known_aids:
                test_scheme = EMV_AIDS.get(test_aid, "Unknown Scheme")
                aid_bytes = toBytes(test_aid)
                select_cmd = [0x00, 0xA4, 0x04, 0x00, len(aid_bytes)] + aid_bytes + [0x00]
                resp_hex, sw1, sw2 = send_apdu(connection, select_cmd, f"DIRECT SELECT {test_scheme} ({test_aid})")
                if sw1 == 0x90 and sw2 == 0x00:
                    aid = test_aid
                    break

        if not aid:
            print("Failed to find any supported EMV application on this card.")
            return card_data

        scheme = EMV_AIDS.get(aid, "Unknown Scheme")
        card_data["Scheme"] = scheme
        print(f"\nProceeding with AID: {aid} ({scheme})")

        # 3. Select the specific AID (if we haven't just selected it directly)
        # If we found the AID via PSE, we need to select it. If we found it via direct selection, re-selecting it is harmless.
        aid_bytes = toBytes(aid)
        select_aid = [0x00, 0xA4, 0x04, 0x00, len(aid_bytes)] + aid_bytes + [0x00]
        resp_hex, sw1, sw2 = send_apdu(connection, select_aid, "SELECT AID")
        
        if sw1 != 0x90 or sw2 != 0x00:
            print("Failed to select the application.")
            return card_data

        # 4. GPO
        pdol_data = [0x83, 0x00]
        if resp_hex:
            try:
                select_tlvs = parse_tlv(resp_hex)
                pdol_data = construct_pdol(select_tlvs)
            except Exception as e:
                print(f"Failed to construct PDOL: {e}")
                
        gpo_command = [0x80, 0xA8, 0x00, 0x00, len(pdol_data)] + pdol_data + [0x00]
        resp_hex, sw1, sw2 = send_apdu(connection, gpo_command, "GET PROCESSING OPTIONS")

        if sw1 != 0x90 or sw2 != 0x00:
            print("GPO failed. The card likely requires a specific PDOL construction.")
            return

        # Extract AFL (Application File Locator)
        afl_hex = ""
        if resp_hex.startswith("80"):
            afl_hex = resp_hex[4:]
        elif resp_hex.startswith("77"):
            tlvs = parse_tlv(resp_hex)
            afl_tlv = find_tag_in_list(tlvs, "94")
            if afl_tlv:
                afl_hex = afl_tlv.value

        if not afl_hex:
            print("Could not find AFL in GPO response.")
            return card_data

        print(f"\nAFL: {afl_hex}")

        # 4. Read Records based on AFL
        afl_bytes = bytearray.fromhex(afl_hex)
        for i in range(0, len(afl_bytes), 4):
            if i + 3 >= len(afl_bytes):
                break
                
            sfi = afl_bytes[i] >> 3
            first_record = afl_bytes[i+1]
            last_record = afl_bytes[i+2]
            
            for record in range(first_record, last_record + 1):
                p2 = (sfi << 3) | 4
                read_record_cmd = [0x00, 0xB2, record, p2, 0x00]
                resp_hex, sw1, sw2 = send_apdu(connection, read_record_cmd, f"READ RECORD (SFI {sfi}, Rec {record})")
                
                if sw1 == 0x90 and sw2 == 0x00:
                    try:
                        tlvs = parse_tlv(resp_hex)
                    except Exception:
                        continue
                    
                    pan_tlv = find_tag_in_list(tlvs, "5A")
                    if pan_tlv:
                        card_data["PAN"] = pan_tlv.value.rstrip("F")

                    expiry_tlv = find_tag_in_list(tlvs, "5F24")
                    if expiry_tlv:
                        val = expiry_tlv.value
                        if len(val) >= 4:
                            card_data["Expiry"] = f"{val[2:4]}/{val[0:2]}"
                            
                    name_tlv = find_tag_in_list(tlvs, "5F20")
                    if name_tlv:
                        try:
                            card_data["Name"] = bytes.fromhex(name_tlv.value).decode('ascii').strip()
                        except:
                            pass
                            
                    track2_tlv = find_tag_in_list(tlvs, "57")
                    if track2_tlv:
                        t2_pan, t2_exp = extract_track2_data(track2_tlv.value)
                        if t2_pan and card_data["PAN"] == "Not Found":
                            card_data["PAN"] = t2_pan
                        if t2_exp and card_data["Expiry"] == "Not Found":
                            card_data["Expiry"] = f"{t2_exp[2:4]}/{t2_exp[0:2]}"

    except Exception as e:
        print(f"\nAn error occurred during communication: {e}")
        
    return card_data


def read_card():
    cardmonitor = CardMonitor()
    cardobserver = EMVCardObserver()
    cardmonitor.addObserver(cardobserver)

    print("Waiting for a card to be tapped... (Press Ctrl+C to stop)")

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nStopping monitor...")
    finally:
        cardmonitor.deleteObserver(cardobserver)

if __name__ == "__main__":
    read_card()
