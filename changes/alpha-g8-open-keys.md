---
pr: pending
branch: alpha/g8-open-keys
---
Approve and remember now pins every detail of the approved request (F-25, G-8, D-028). A remembered rule records the details the owner unticked as open keys (`allow.open`), and the gateway covers a request only if every detail it carries is pinned or open. Before this, a rule made from a request with no details (or with every detail unticked) approved the same request with any details. The dashboard's remember sheet sends the unticked details as `open` (the old `unpin` name still works). Remembered rules already stored are closed in place by an automation schema step: they keep their pinned details, cover nothing extra, and a parameterless one covers only parameterless requests. Rules written by hand keep today's reading unless they set `open`. Widening the open keys or constraining a new detail on a closed rule counts as widening and needs a fresh passkey.
