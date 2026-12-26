<!-- SPDX-License-Identifier: Apache-2.0 -->
# How a built-in app keeps your items (WO-103)

Notes, Contacts, Calendar, Boards, Wellness, Clock and Legacy's saved chats all keep their items in one shared part of the gateway. An *item* is one note, one contact, one event. Think of a filing cabinet with a clerk in front of it.

## Three layers, each with one job

| Layer | File | What it knows |
|---|---|---|
| The cabinet | [`store.py`](../../core/onemind_core/builtin_apps/store.py) | One file for each item, with every version in it. It reads, writes and removes files. It does not know who anybody is. |
| The clerk | [`records.py`](../../core/onemind_core/builtin_apps/records.py) | Who may read, who may change, what "deleted" and "bring back" mean. |
| The index card box | [`listing.py`](../../core/onemind_core/builtin_apps/listing.py) | The order of a list, where the next page starts, and the numbers beside "all", "shared with me", each kind, tag and place. |

Only the cabinet has to change when an app keeps its items somewhere else, as Calendar will.

## Why a list is quick

Opening a thousand files to show one page is slow. The clerk keeps a card for each item: its newest version, and the *stamp* of its file (name, times, size and number on the disk). For the next list it looks only at the stamps, and opens a file again only when its stamp changed. Every save writes a new file and swaps it in, so a change always gives a new stamp. The cards live in memory and are made again after a restart. Up to 32 million letters of text are kept for each app; items beyond that are opened when their text is needed.

## Why no item is lost between pages

The mark for the next page says "after this item, in this order", not "from number 51". When someone adds or deletes an item while you turn the pages, nothing slides over the edge. The mark is text that only the gateway reads. An agent gets titles with passwords, e-mail and network addresses blacked out, so for an agent the order by title and the mark are made from that title too.

## Deleting, in two steps

1. **Delete** adds a version that says "deleted". The item leaves every list and the search, and only its author can see it, under recently deleted. Nothing is removed from the disk, and there is no time limit.
2. **Delete for good** works only on an item that is already deleted. It removes the text, every version and the files beside it. An empty file with the item's id stays, so that a later import does not make the item again. Backups made earlier keep their copy.

**Bring back** adds a version too, so nothing in the history is lost. The same request can make an earlier version the newest one. It takes the text, title, tags and place from that version, but not who it was shared with: old sharing never comes back by itself.

## Files beside a note

A file added to a note stands on the disk under its own id, never under its name. The name is only a label inside that file, so no name can lead out of the folder. That is why no name has to be refused: [`attachments.py`](../../core/onemind_core/builtin_apps/notes/attachments.py) makes it plain instead. Every kind of space becomes a normal one, a slash becomes `-`, and characters nobody can see go. (A Mac writes such an invisible space into every screenshot's name, before AM or PM.) The joiner that holds a family emoji together, or that shapes the letter before it in Persian and the Indic scripts, stays. The answer tells the name as it was kept.

## What an agent can and cannot do

An agent sees only what is shared with it, and its numbers count only that. It never sees deleted items: not in the API, not in MCP, not on the command line. It can ask to delete or to bring back, and an owner approves each request. There is no request, no tool and no command that deletes for good.

## Check yourself

1. Why must the stamp be read before the file, and not after?
2. Why does bringing back an earlier version leave the sharing as it is now?
