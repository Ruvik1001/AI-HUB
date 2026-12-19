# Dedicated server access

A root password that appeared in chat is compromised. Do not use, store, or repeat it.

Before any deploy:

1. Rotate the root password out of band.
2. Disable SSH password login.
3. Create a non-root deploy user.
4. Install an SSH public key for that user.
5. Put host secrets on the server, not in chat or Git.

Until those steps are done, Prompt 09 / dedicated pilot stays closed. Deploy scripts remain in `deploy/scripts`.
