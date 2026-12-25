---
pr: pending
branch: wo/31-hub-delete-only-if-unchanged
---
A synced delete removes only the version that was seen (#699, #700). New `POST /v1/sync/delete` takes the revision and the hash of the file a sync client wants to delete. If somebody changed the file since, the box answers 412 and the newer version stays. The deleted file goes to the Trash and can be restored. A folder goes only when it is empty, so files the client never saw are never taken along. The same callers as for a sync commit may use it, and the existing Trash operation is unchanged.
