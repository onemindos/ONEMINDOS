<!-- SPDX-License-Identifier: Apache-2.0 -->
# Home share recycle storage (FILES-SHARE-01, #235)

Debian Samba's recycle module moves Home share file deletions to
`/data/onemind/files/.system/trash/.smb/<space>`. The repository preserves the
folder tree and keeps repeated deletions of the same name. It is outside every
share. The person's Files Trash reads it directly and can restore an entry,
including a Samba-generated `Copy #… of …` name. These files count against the
person's quota and share the normal Trash retention and approved emptying.

Time Machine keeps its own version retention and size budget. Samba removes
empty directories normally and logs failed recycle moves before its built-in
permanent-delete fallback. The repository must stay writable on the same
filesystem as the share.

See the [Samba recycle module manual](https://www.samba.org/samba/docs/current/man-html/vfs_recycle.8.html).
