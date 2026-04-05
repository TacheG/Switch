#!/usr/bin/python3
import sys
import struct
import wrapper
import threading
import time
from wrapper import recv_from_any_link, send_to_link, get_switch_mac, get_interface_name

root_bridge = None
root_path_cost = 0

def parse_ethernet_header(data):
    # Unpack the header fields from the byte array
    #dest_mac, src_mac, ethertype = struct.unpack('!6s6sH', data[:14])
    dest_mac = data[0:6]
    src_mac = data[6:12]

    # Extract ethertype. Under 802.1Q, this may be the bytes from the VLAN TAG
    ether_type = (data[12] << 8) + data[13]

    vlan_id = -1
    vlan_tci = -1
    # Check for VLAN tag (0x8200 in network byte order is b'\x82\x00')
    if ether_type == 0x8200:
        vlan_tci = int.from_bytes(data[14:16], byteorder='big')
        vlan_id = vlan_tci & 0x0FFF  # extract the 12-bit VLAN ID
        ether_type = (data[16] << 8) + data[17]

    return dest_mac, src_mac, ether_type, vlan_id, vlan_tci

def create_vlan_tag(ext_id, vlan_id):
    # Use EtherType = 8200h for our custom 802.1Q-like protocol.
    # PCP and DEI bits are used to extend the original VID.
    #
    # The ext_id should be the sum of all nibbles in the MAC address of the
    # host attached to the _access_ port. Ignore the overflow in the 4-bit
    # accumulator.
    #
    # NOTE: Include these 4 extensions bits only in the check for unicast
    #       frames. For multicasts, assume that you're dealing with 802.1Q.
    return struct.pack('!H', 0x8200) + \
           struct.pack('!H', ((ext_id & 0xF) << 12) | (vlan_id & 0x0FFF))

def read_switch_config(fileName):
    switchConfig = {}
    switch_priority = 0

    # Open config file of the current switch
    with open(fileName) as f:
        # From each line read the interface and what type it is (Trunk / Access)
        # If Access we have the vlan ID, if Trunk we have 'T'
        # Also store the priority of the switch, used later for BID
        for line in f:
            v = line.strip().split()
            if len(v) > 1:
                interface = v[0]
                vType = v[1]

                if vType.isdigit():
                    switchConfig[interface] = {'type': "Access", 'vid': vType, 'role': 'dp', 'state': 'FORWARDING'}
                else:
                    switchConfig[interface] = {'type': "Trunk", 'vid': vType, 'role': 'dp', 'state': 'FORWARDING'}
            elif len(v) == 1:
                switch_priority = int(v[0])
    
    return switchConfig, switch_priority

# Compute the Extended VID as the sum of nibbles of Source Mac Address
def compute_extID(src_mac):
    ext_id = 0

    for byte in src_mac:
        # Each byte is composed of high nibble and low niggle as below
        high_nibble = byte >> 4

        low_nibble = byte & 0x0F

        ext_id += high_nibble + low_nibble

    # Overflow
    ext_id &= 0xF
    return ext_id

# Create and send Hello Protocol Data Units (HDPU) each second to check if all links are up
def create_send_hpdu_header(interfaces, switchConfig):
    # HDPU header contains 1 byte as data
    dest_mac = b'\xff\xff\xff\xff\xff\xff'
    src_mac = get_switch_mac()
    ethertype = b'\x08\x00'
    data = b'\xff'

    hdpu = dest_mac + src_mac + ethertype + data

    # Only send HDPU packets through FORWARDING ports (Designated or Root ports)
    while True:
        for i in interfaces:
            if switchConfig[get_interface_name(i)]['state'] == 'FORWARDING':
                send_to_link(i, len(dest_mac + src_mac + ethertype + data), hdpu)
        time.sleep(1)

# Poli Protocol Data Units(PPDU) sent every 2 seconds to assign each 
# port between every switch a role and state. ROLES:(Designated-Port, Root-Port, Blockd-Port)
# States: (FORWARDING, BLOCKING)
def create_send_ppdu_header(interfaces, bridge_id, switchConfig):
    global root_bridge
    global root_path_cost
    ctr = 0
    while True:

        if root_bridge == None:
            continue
    
        src_mac = get_switch_mac() # 6
        dest_mac = b'\x01\x80\xC2\x00\x00\x00' # 6
        llc_length = struct.pack('!H', 56) # 2
        llc_header = b'\x42\x42\x03' # 3
        
        protocolID = b'\x00\x02' # 2
        protocolVersion = b'\x00' # 1
        PPDU_type = b'\x80' # 1
        seq = struct.pack('!L', 0)

        flags = b'\x00' # 1
        rootBridgeId = root_bridge # 8
        rootPathCost = struct.pack('!L', root_path_cost) # 4
        bridgeId = bridge_id # 8
        # portId 

        message_age = struct.pack('!H', 0) # 2
        helloTime = struct.pack('!H', 2) # 2
        forwardDelay = struct.pack('!H', 15) # 2
        max_age = struct.pack('!H', 20) # 2

        first = dest_mac + src_mac + llc_length + llc_header
        ppduheader = first + protocolID + protocolVersion + PPDU_type
        config = flags + rootBridgeId + rootPathCost + bridgeId
        config2 = message_age + max_age + helloTime + forwardDelay

        seq = ctr % 100
        # Only send packets through FORWARDING states and that goes to a SWITCH (of type Trunk)
        for i in interfaces:
            if switchConfig[get_interface_name(i)]['state'] == 'FORWARDING' and switchConfig[get_interface_name(i)]['type'] == 'Trunk':
                send_to_link(i, 56, ppduheader + struct.pack('!L', seq) + config + struct.pack('!H', i) + config2)
        ctr += 1
        time.sleep(2)

# Forward data frame
def forward_frame(switchConfig, data, length, interface, port_dest, unicastKnownDest):
    dest_mac, src_mac, ethertype, vlan_id, vlan_tci = parse_ethernet_header(data)

    # Get the config for the current port and the from the message came from
    conf_src = switchConfig.get(get_interface_name(interface))
    type_src = conf_src['type']
    vlan_src = conf_src['vid']

    conf_dest = switchConfig.get(get_interface_name(port_dest))
    type_dest = conf_dest['type']
    vlan_dest = conf_dest['vid']

    # If it goes to a BLOCKING port or comes from a BLOCKING port then drop the packet
    if conf_dest['state'] == "BLOCKING" or conf_src['state'] == "BLOCKING":
        return

    # Now there are many cases:
    #   - Access -> Access
    #   - Access -> Trunk
    #   - Trunk -> Access
    #   - Trunk -> Trunk
    if type_src == "Access":

        if type_dest == "Access":
            # If is unicast and the destination is known then we have to check the extended VID, not only the VLAN Id
            # Also there is no tag as it comes from Access so we don't have to modify the packet to add or remove the tag
            src_extID = compute_extID(src_mac)
            dest_extID = compute_extID(dest_mac)

            if int(vlan_src) == int(vlan_dest):
                if unicastKnownDest:
                    if src_extID == dest_extID:
                        send_to_link(port_dest, length, data)
                else:
                    send_to_link(port_dest, length, data)
        elif type_dest == "Trunk":
            # If is Access -> Trunk we have to add the tag to the packet as it does not have one.
            # By tag we reffer to 802.1Q tag format containing TPID 0x8200, the extended VID and the vlan Id
            tag = create_vlan_tag(compute_extID(src_mac), int(vlan_src))
            send_to_link(port_dest, length + 4, data[0:12] + tag + data[12:])

    elif type_src == "Trunk":
        # You can notice a difference between this extended Vid for Trunk -> Anything
        # The packet comes tagged so we are going to use this time the extended id from the frame
        src_extID = (vlan_tci >> 12) & 0xF
        dest_extID = compute_extID(dest_mac)

        # Same cases, if it is unicast with known destination then check the extended VID
        if type_dest == "Access":
            if int(vlan_id) == int(vlan_dest):
                if unicastKnownDest:
                    if src_extID == dest_extID:
                        # When sent to Access we have to remove the tag
                        send_to_link(port_dest, length - 4, data[0:12] + data[16:])
                else:
                    # Sent to access, we have to remove the tag
                    send_to_link(port_dest, length - 4, data[0:12] + data[16:])
        elif type_dest == "Trunk":
            # IF it is sent to Trunk, just send the same packet, nothing needed
            send_to_link(port_dest, length, data)


def main():
    global root_bridge
    global root_path_cost

    switch_id = sys.argv[1]
    fileName = "configs/switch" + switch_id + ".cfg"


    num_interfaces = wrapper.init(sys.argv[2:])
    interfaces = range(0, num_interfaces)

    # Initialize CAM table
    mac_table = {}

    # Read the switch Config file
    switchConfig, switch_priority = read_switch_config(fileName)
    
    # Compute the BID (Bridge Id) as switch_priority + the mac of the switch
    bridge_id = struct.pack('!H', switch_priority) + get_switch_mac()
    
    # Initialize the root port Id as None as no port has been assigned that role
    root_port_id = None

    # Every switch considers himself the root bridge and the cost to the bridge
    root_path_cost = 0
    root_bridge = bridge_id

    # Send HDPU and PPDU headers using threads every second
    t = threading.Thread(target=create_send_hpdu_header, args=[interfaces, switchConfig])
    t.start()

    s = threading.Thread(target=create_send_ppdu_header, args=[interfaces, bridge_id, switchConfig])
    s.start()

    while True:
        interface, data, length = recv_from_any_link()

        # If the destination is the address used by 802.1D-2004 for the PPDU packets,
        # we update root bridge, root port, designated ports and blocked ports
        if data[0:6] == b'\x01\x80\xC2\x00\x00\x00':
            # Parse the data from the header
            # First 25 bytes are DEST_MAC + SRC_MAC + LLC_LENGTH + LLC_HEADER + PPDU_HEADER
            config = data[25:]
            # We only need the sender s current root bridge, pathCost to the root bridge,
            # the sender Bridge Id and the port from which it came
            received_rootBridge = config[1:9]
            received_rootPathCost = int.from_bytes(config[9:13], byteorder="big")
            received_senderBridgeId = config[13:21]
            received_portId = int.from_bytes(config[21:23], byteorder="big")

            # Every link has the cost 19 Mbps so the path to our current switch is +19 of the sender s path cost
            current_cost = received_rootPathCost + 19

            new_root_port_id = root_port_id

            # If the current root bridge Id is bigger than the sender s root bridge Id
            # then we need to change the current root bridge to the sender s root bridge.
            # Also the root port will be changed
            if root_bridge > received_rootBridge:
                root_bridge = received_rootBridge
                root_path_cost = current_cost
                new_root_port_id = interface
            
            # If they have the same root bridge, we check which is closer to the root bridge
            # That will be the new root port
            if root_bridge == received_rootBridge:

                if root_path_cost > current_cost:
                    new_root_port_id = interface

                elif root_path_cost == current_cost:

                    # If both have same cost then we go by the BID of the sender and current BID

                    if bridge_id < received_senderBridgeId:
                        new_root_port_id = interface
            
            # If new root port have been chosen then mark it as FORWARDING in our config
            if root_port_id != new_root_port_id:
                root_port_id = new_root_port_id
                switchConfig[get_interface_name(root_port_id)]['role'] = 'rp'
                switchConfig[get_interface_name(root_port_id)]['state'] = 'FORWARDING'

            if root_port_id != interface:
                # If we the interface is not the current root port

                # If the current switch is the root bridge then all ports should be designated
                if bridge_id == root_bridge:
                    switchConfig[get_interface_name(interface)]['role'] = 'dp'
                    switchConfig[get_interface_name(interface)]['state'] = 'FORWARDING'
                
                else:
                    # If not, we check:
                    # If the current path is less than the second path
                    # If the cost is equal then we check the BID id of both
                    # If the BID is equal then we choose by the port Id
                    designated = False
                    if root_path_cost < received_rootPathCost:
                        designated = True
                    elif root_path_cost == received_rootPathCost:
                        if bridge_id < received_senderBridgeId:
                            designated = True
                        elif bridge_id == received_senderBridgeId:
                            if interface < received_portId:
                                designated = True

                    # If designated is marked as True then he port should be Designated if not Blocked Port
                    if designated:
                        switchConfig[get_interface_name(interface)]['role'] = 'dp'
                        switchConfig[get_interface_name(interface)]['state'] = 'FORWARDING'
                    else:
                        switchConfig[get_interface_name(interface)]['role'] = 'bp'
                        switchConfig[get_interface_name(interface)]['state'] = 'BLOCKING'
            
            continue
            
        


        dest_mac, src_mac, ethertype, vlan_id, vlan_tci = parse_ethernet_header(data)

        # If the packet is HDPU we drop it
        if ethertype == 0x0800 and data[14:] == b'\xff' and dest_mac == b'\xff\xff\xff\xff\xff\xff':
            continue

        # If it came from a blocked link then drop it
        if switchConfig.get(get_interface_name(interface))['state'] == "BLOCKING":
            continue

        port_src = mac_table.get(src_mac)
        port_dest = mac_table.get(dest_mac)

        # If source mac not in mac table add it along with it's port
        if port_src is None:
            mac_table[src_mac] = interface


        # If destination mac address is unicast then
        if not dest_mac[0] & 1:
            # Known destination
            if port_dest is not None:
                forward_frame(switchConfig, data, length, interface, port_dest, True)
            else:
                # Unknown destinaton broadcast
                for i in interfaces:
                    if i != interface:
                        forward_frame(switchConfig, data, length, interface, i, False)
        else:
            # Not unicast then broadcast
            for i in interfaces:
                if i != interface:
                    forward_frame(switchConfig, data, length, interface, i, False)

if __name__ == "__main__":
    main()