---
pr: 2594
branch: feat/files-selected-smaller-copies
---
Select up to four JPEG or PNG images in Files and review the smaller JPEG copies before saving them in the same folder. Files shows which copies were saved, lets you cancel the rest, and offers one retry when the image service is temporarily unavailable. The box uses Debian's existing isolated image tool and preserves the originals. If you sign out or lose access before a copy is saved, that copy is not made.

If Files cannot verify a copy after it was created, it asks you to check the destination. Files counts only confirmed copies as saved. Repeating the same request returns the same result without making another copy.
