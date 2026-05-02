import sys
import argparse
from emv_constants import EMV_AIDS, APDU_INS
from tlv_parser import parse_tlv

class APDUCommandParser:
    def __init__(self, hex_string):
        self.raw_hex = hex_string.replace(" ", "").strip().upper()
        self.cla = None
        self.ins = None
        self.p1 = None
        self.p2 = None
        self.lc = 0
        self.data = ""
        self.le = None
        self.parse()

    def parse(self):
        if len(self.raw_hex) < 8:
            raise ValueError("APDU Command too short. Must be at least 4 bytes (8 hex characters).")

        self.cla = self.raw_hex[0:2]
        self.ins = self.raw_hex[2:4]
        self.p1 = self.raw_hex[4:6]
        self.p2 = self.raw_hex[6:8]

        remaining = self.raw_hex[8:]
        
        if not remaining:
            return # No Lc, Data, or Le

        # Case 1: Only Le (1 byte)
        if len(remaining) == 2:
            self.le = remaining
            return
            
        # Case 2: Lc + Data + optional Le
        self.lc = int(remaining[0:2], 16)
        data_len_hex = self.lc * 2
        
        if len(remaining) >= 2 + data_len_hex:
            self.data = remaining[2:2+data_len_hex]
            after_data = remaining[2+data_len_hex:]
            if len(after_data) == 2:
                self.le = after_data
        else:
            raise ValueError("Invalid Lc length or missing data.")

    def explain(self):
        ins_name = APDU_INS.get(self.ins, "UNKNOWN COMMAND")
        print("=== APDU Command Analysis ===")
        print(f"Raw: {self.raw_hex}")
        print(f"CLA: {self.cla}")
        print(f"INS: {self.ins} ({ins_name})")
        print(f"P1 : {self.p1}")
        print(f"P2 : {self.p2}")
        
        if self.lc:
            print(f"Lc : {self.lc:02X} (Length of Data: {self.lc} bytes)")
            print(f"Data: {self.data}")
            
            # Special explanation for SELECT command (A4)
            if self.ins == "A4" and self.p1 == "04":
                aid = self.data
                scheme = EMV_AIDS.get(aid, "Unknown Scheme")
                print(f"  -> Selecting AID: {aid} ({scheme})")
                
            # Special explanation for GPO (A8)
            if self.ins == "A8":
                print("  -> Getting Processing Options. Data contains PDOL values.")

        if self.le:
            print(f"Le : {self.le} (Expected Response Length)")
        print("=============================\n")


class APDUResponseParser:
    def __init__(self, hex_string):
        self.raw_hex = hex_string.replace(" ", "").strip().upper()
        if len(self.raw_hex) < 4:
            raise ValueError("APDU Response too short. Must be at least 2 bytes (Status Words).")
            
        self.sw1 = self.raw_hex[-4:-2]
        self.sw2 = self.raw_hex[-2:]
        self.data = self.raw_hex[:-4]

    def explain(self):
        print("=== APDU Response Analysis ===")
        print(f"Status Word (SW1 SW2): {self.sw1} {self.sw2}")
        
        if self.sw1 == "90" and self.sw2 == "00":
            print("Status: SUCCESS (90 00)")
        elif self.sw1 == "6A" and self.sw2 == "81":
            print("Status: ERROR - Function not supported (6A 81)")
        elif self.sw1 == "6A" and self.sw2 == "82":
            print("Status: ERROR - File not found (6A 82)")
        else:
            print("Status: OTHER")

        if self.data:
            print(f"Response Data ({len(self.data)//2} bytes):")
            print(f"{self.data}")
            print("\n--- Parsed TLV Data ---")
            try:
                tlv_objects = parse_tlv(self.data)
                for tlv in tlv_objects:
                    tlv.print_tree()
            except Exception as e:
                print(f"Failed to parse as TLV: {e}")
        else:
            print("No Response Data.")
        print("==============================\n")

def main():
    parser = argparse.ArgumentParser(description="Parse EMV APDU Commands and Responses")
    parser.add_argument("-c", "--command", type=str, help="Hex string of APDU Command (e.g., 00A4040007A000000003101000)")
    parser.add_argument("-r", "--response", type=str, help="Hex string of APDU Response (e.g., 6F1A840E315041592E5359532E4444463031A5088801025F2D02656E9000)")
    
    args = parser.parse_args()

    if not args.command and not args.response:
        parser.print_help()
        return

    if args.command:
        try:
            cmd = APDUCommandParser(args.command)
            cmd.explain()
        except Exception as e:
            print(f"Error parsing command: {e}")

    if args.response:
        try:
            resp = APDUResponseParser(args.response)
            resp.explain()
        except Exception as e:
            print(f"Error parsing response: {e}")

if __name__ == "__main__":
    main()
