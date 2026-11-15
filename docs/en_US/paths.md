# 6. The two paths of use [normative]

- There are two paths, and both are supported. They differ in what they guarantee, and the difference is declared here so that nobody decides with wrong information.

### Hosted path

- It is AT and the folder. The binary is opened in the Working Folder, `at-cli webapp run --port N` brings the WebApp up, the Wizard opens when there is no parameter, and the `cli` does the rest. There is no container at all, and the person needs neither Podman nor anything beyond the binary.

- **There is no isolation**, and AT promises none on this path: a compromise of the WebApp is a process compromise on your machine, with access to what your user has. In exchange, AT listens only on the local loop by default.

- `at-cli webapp run --port N` listens on `127.0.0.1:N`, with no draw, no TLS and no proxy: AT installs and runs none of them. Leaving the loop is the instance's infrastructure — a proxy with TLS and identity in front, such as a Caddy with forward-auth, for example, is the instance's, and not AT's. What AT does on its side is refuse an identity that arrives without the gate secret (§7b).

- The integrations (§7) can exist without a container: whoever installs the service on their own and points AT at it uses the service, knowing that the state of that service is no longer AT's business — and therefore that the folder backup does not cover it. Approving a risky demand, here, happens on the machine itself; notification, for its part, is not a §7 service — it is the PWA's own Web Push (§7f).

- **Exposure is the instance's, and AT receives it with an identity.** What the hosted path does **not** have is the container isolation — and it is that lack of isolation, and not the absence of a gate, that holds it at `A` and not at `S` ([The security posture](rules.md#the-security-posture)). Container isolation remains the container path's alone (§7).

- **The third-party binaries are not in the clone.** `gitleaks` and the checker's tarball are pinned by `manifest.json` (name, version, official URL, `sha256`) and pulled by `python3 -m release.fetch`, which a clone has to run before running or packing AT ([External dependency](rules.md#external-dependency)).

- **The checker exists only where its tarball was built.** The `spelling-checker` (LanguageTool with a minimal JRE, a process of AT; §7d) travels today for Linux x64 only. On Windows and macOS it is **unavailable**: AT comes up normally, says one line, and whoever asks the checker gets "unavailable".

### Container path

- It is **`at-deploy`** building the WebApp's container from a pinned image (§7). Here there is isolation, and it exists for a specific reason: **containing the blast radius of the WebApp**. A compromise of it reaches what the container reaches, and nothing else. The spelling checker is not part of that account: it is a process AT brings up on both paths, with no container (§7d).

- A service that needs to talk to AT — and not AT to the service — has a delimited scope: a credential with a declared role, and only what that role allows. Least privilege, applied.

- The container path is where the WebApp runs isolated, behind the instance's proxy, which is who proves the identity of whoever arrives (§7b).

- **The environment is built by a second artifact, and the folder is still served by `at-cli`.** `at-deploy` is a `cli`, the way `at-cli` is, and the deploying sequence is `container up`, `status`, `update` and `down`. Both files are needed on this path, and `at-cli` serves the folder with the deploy tool absent: it is `at-cli` that reads the gate secret (`AT_GATE_FILE` or `App/gate`) and refuses an identity from outside when it has no way to check it.
