---
pr: 0
branch: claude/xr-spatial-input
---
Controllers and hands in the headset (issue #816): on /spatial, a trigger pull or a pinch released without moving selects what the controller's ray points at, the grip (or a pinch held and dragged past 3 cm) grabs and moves the twin, and two grabs scale it and turn it about the vertical axis like a map on a phone. The palm-up system pinch stays with the browser, gaze and screen taps are ignored, and the kind of input is read from what the headset reports, never from the user agent. Input only moves the view: nothing in the input layer can reach the network, an action or an approval, and the IWER suite fails if a scripted input sends any write. A status line under the scene shows selects, grabs and the twin's scale and turn. Device proof on a Quest Pro is still a hand step.
