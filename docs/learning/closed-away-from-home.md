<!-- SPDX-License-Identifier: Apache-2.0 -->
# Closed away from home

**What this is about.** A OneMind box on a laptop travels. At home, the devices in your network may reach the box: its dashboard, a shared folder, SSH if you use it. In a hotel or a café the box used to answer the same way, to everybody in the same Wi-Fi. Now it does not (WO-122).

## What you notice

- **At home:** nothing changes. Every network you use today counts as home.
- **On a network that is marked away:** nobody in that network can open anything on the box, and the box does not call out its name there. Your phone still reaches the box through your private mesh, and the box itself can still use the internet.
- `onemind network show` says for each network whether it is home or away, and whether the doors are open or closed.

## How it works, step by step

1. A computer has one or more **network cards**: the cable socket, the Wi-Fi card, a USB adapter. The firewall looks at the card a packet arrives on, not at the address it claims to come from. Hotels use the same address ranges as homes, so an address proves nothing.
2. Every card starts **closed**. The firewall has a short list of cards that are open, and that list is empty when the box starts.
3. When NetworkManager (the program that connects cable and Wi-Fi) brings up a network, it calls a small OneMind script and waits for it. The script reads the **mark** of that network. No mark, or "home": the card goes on the list. "away": it does not.
4. If the script cannot read the mark, or something goes wrong, the card is simply not on the list. That is the reason for a list of open cards instead of a list of closed ones: every mistake ends in "closed", and a card nobody knew about, like a USB adapter plugged in later, is closed without anybody having to notice it.
5. A closed door at home would be bad too: you could not reach your own box. So the script tries again when the network is up and once more after the start. If an update ever breaks this, the box notices that a home network is still closed and goes back to the version before.

## What a stranger in the hotel can still see

The box still has to talk to the network to use it. Its hardware address, the name it gives when it asks the router for an address, the servers it connects to, and an answer to a "ping" are visible. The mesh's own port, 41641, answers only to machines that hold a key of your mesh.

## Marking a network

There is no button yet; the question "Is this your home network?" is separate work. On the box, as root:

```
nmcli connection modify "Hotel Wi-Fi" connection.zone away     # closed, at once
nmcli connection modify "Hotel Wi-Fi" connection.zone ""       # no mark: home
```

Use `nmcli`, not an editor: a file changed by hand is read at the next connect or start, not at once.
