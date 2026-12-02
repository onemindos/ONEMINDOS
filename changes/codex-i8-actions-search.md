---
pr: pending
branch: codex/i8-actions-search
---
The command bar now finds actions as well as items: the gateway's own tools and each record app's list and propose tools appear as `action` hits, shown only to people whose role may call the route behind them (an owner alone sees the ones that file approval requests). A read action runs from the Ask bar; a write or destructive action never runs there and files nothing until an app is named and approved. Titles also match a part of a word ("arage" finds "Garage") through a trigram index tried only after a word match finds nothing; the search index file is rebuilt once on first use.
