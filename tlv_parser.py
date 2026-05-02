import binascii
from emv_constants import EMV_TAGS

class TLV:
    def __init__(self, tag, length, value, children=None):
        self.tag = tag.upper()
        self.length = length
        self.value = value.upper() if isinstance(value, str) else value
        self.children = children or []
        self.tag_name = EMV_TAGS.get(self.tag, "Unknown Tag")

    def __repr__(self):
        return f"<TLV Tag={self.tag} ({self.tag_name}) Len={self.length} Val={self.value}>"

    def print_tree(self, indent=0):
        prefix = "  " * indent
        print(f"{prefix}[{self.tag}] {self.tag_name} (Len: {self.length}): {self.value}")
        for child in self.children:
            child.print_tree(indent + 1)

    def find_tag(self, target_tag):
        """Recursively search for a tag and return the first matching TLV object."""
        target_tag = target_tag.upper()
        if self.tag == target_tag:
            return self
        for child in self.children:
            result = child.find_tag(target_tag)
            if result:
                return result
        return None

def find_tag_in_list(tlv_list, target_tag):
    """Search for a tag in a list of TLV objects."""
    for tlv in tlv_list:
        result = tlv.find_tag(target_tag)
        if result:
            return result
    return None


def is_constructed(tag_byte):
    """Check if the tag is constructed (bit 6 is 1)."""
    return (tag_byte & 0x20) != 0


def parse_tlv(hex_string):
    """
    Parse a BER-TLV encoded hex string into a list of TLV objects.
    """
    hex_string = hex_string.replace(" ", "").strip()
    if not hex_string:
        return []

    try:
        data = bytearray.fromhex(hex_string)
    except ValueError:
        raise ValueError("Invalid hex string provided to TLV parser.")

    tlv_list = []
    i = 0
    while i < len(data):
        # 1. Parse Tag
        tag_start = i
        tag_byte = data[i]
        
        # If the lower 5 bits are 11111 (0x1F), the tag spans multiple bytes
        if (tag_byte & 0x1F) == 0x1F:
            i += 1
            while i < len(data) and (data[i] & 0x80) != 0:
                i += 1
            i += 1 # Include the last byte of the tag
        else:
            i += 1
            
        tag_hex = data[tag_start:i].hex().upper()

        if i >= len(data):
            break # Premature end

        # 2. Parse Length
        len_byte = data[i]
        i += 1
        
        if (len_byte & 0x80) == 0:
            # Short form length (1 byte, 0-127)
            length = len_byte
        else:
            # Long form length
            num_len_bytes = len_byte & 0x7F
            length = int.from_bytes(data[i:i+num_len_bytes], byteorder='big')
            i += num_len_bytes

        # 3. Parse Value
        value_data = data[i:i+length]
        value_hex = value_data.hex().upper()
        i += length

        # 4. Check if Constructed
        children = []
        if is_constructed(data[tag_start]) and length > 0:
            try:
                children = parse_tlv(value_hex)
            except Exception:
                # If parsing fails, it might not be a valid constructed object despite the bit
                pass

        tlv_list.append(TLV(tag_hex, length, value_hex, children))

    return tlv_list

# Test code
if __name__ == "__main__":
    test_hex = "6F1A840E315041592E5359532E4444463031A5088801025F2D02656E"
    print(f"Testing with: {test_hex}")
    parsed = parse_tlv(test_hex)
    for tlv in parsed:
        tlv.print_tree()
