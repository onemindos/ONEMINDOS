---
pr: 2621
branch: Zeus-Delacruz/open-when-ready
---
After the right password at the box's own screen, the lock now stays up until OneMind behind it can be seen. Before, the web form "Sign in to OneMind" showed for a moment after a sign-in, and "This page is locked" for about a second after an unlock. How it works: the sign-in screen says "Opening OneMind", the page behind it tells the gateway when it shows something a person can use, and only then the lock goes away. If the page is not ready within about ten seconds the lock opens all the same, for the password was right. A lock that is asked for during the wait wins, and so does a gateway that no longer answers: then the screen stays locked and takes the password again.
