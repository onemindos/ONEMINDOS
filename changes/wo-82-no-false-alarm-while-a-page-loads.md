---
pr: pending
branch: wo/82-no-false-alarm-while-a-page-loads
---
Home no longer says "the hub is not answering" or "last known" while it is still loading (WO-82). How the hub is doing (connecting, answering, late or silent) is now decided in one place from what became of the page's own requests, and the desktop Home, the launcher Home, the simple Home and Installed all use that answer. For the first ten seconds at most there is only one quiet line, "Connecting to your box.", and each tile shows its content and works as soon as it arrives. When the box really does not answer, Home says so within ten seconds, as strictly as before: last known values, no green, no decisions. After the computer slept, the page asks the box first and only then speaks. The same goes for the unlock of the box's own screen: Home no longer calls the hub slow, or shows the lock as a fault of a list, after it. No page makes up a time for something it has not read.
