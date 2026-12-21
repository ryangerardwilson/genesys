# genesys

Installs c3po, nebula, l337, tesseract, r2d2, crusade, and skills into `~/OpenSource`, and installs the binaries those tools ship. Each tool reads its own state from Nebula. Genesys does not copy that state.

## Run

```sh
genesys
```

Genesys asks for two things and does not print them:

1. the root GitHub token
2. the Nebula SSH token

Nebula reaches its host through `~/.ssh/del-vc2-proxy` and still needs the key at `~/.ssh/keys/vultr-del-vc2`.

`genesys help` and `genesys version` are the other commands.
