---
pr: pending
branch: wo/72-hub-side-on-main
---
The hub's side of the box's new sign-in screen, where a person picks their name and types their password. Programs of the box's own screen account, and nobody else, can now ask the hub who could open the screen: a name and an id each, the person who used it last first. A web page in the box's own browser, an app in a container and anything on the home network get the same "not found" as for an address that does not exist. When the screen sends the chosen person or a typed name, only that person's password is checked, a wrong name and a wrong password get the same answer, and wrong tries count on one limit for the whole screen, whatever names were tried. After too many wrong tries the hub says how long the wait really is, and which limit it is. Who may open the screen does not change. The screen itself comes in the next pull request; until then today's lock works as before.
