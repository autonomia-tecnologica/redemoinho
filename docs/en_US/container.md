# 7. Container path: the steps [normative]

### Configuration steps

- The steps below are the container path. They are not a requirement for using AT: without them, what one has is the hosted path (§6), which is also supported. "Required" here means required for this path.

#### a. Create the container environment (required)

- This is the main switch of the environment. The person needs Podman installed. **`at-deploy`** checks whether it exists and, if it does not, offers the two ways out: install Podman, or continue on the hosted path. It does not install Podman on its own. From there on, **`at-deploy container up`** brings the WebApp up as a container from a pinned image.

- **The environment is a second artifact, and it only looks after services in containers.** `at-deploy` looks after the WebApp's container and the Podman that runs it. It does not install a proxy, does not install an identity provider, does not configure a private network and does not elevate privilege for any of that. `at-cli` keeps the folder and the app: it reads the same Working Folder and serves it with the deploy tool absent. The boundary between the two is the folder's **state** and not an API — both read it, and the deploy tool is the one that writes the environment's state (`App/services/`, the pin of the images) — and the shared core (paths, `i18n`, files, the table engine) is one source and not two. That is why `at-cli` can promise, by what it is, that it never asks for administration permissions: the code that asks is not in it.

- It is a complex function with a lot of room for error and for a security failure. The security decisions around it are in [Security](rules.md#security).

- Podman is the choice for containers. The WebApp is the service that goes into a container, and it listens on that container's network (item c).

- **The name by which AT is reached is not AT's.** AT does not resolve names, has no DNS and does not know the domain it sits under. The private network or the instance's proxy gives the name and the access; AT listens on the address the folder says (`webapp_host`, `127.0.0.1` by default).

- **Notification has no name of its own and no port of its own.** It is the PWA's Web Push (§7f): the person opens the SAME `https://<name>` as the site and turns notifications on there, and the browser's own push service is what delivers. There is no second name to resolve and no second port to separate them.

- **The certificate is not AT's.** AT installs no CA, has no certificate-delivery flow and does not terminate TLS. The encrypted connection is served by the instance's infrastructure: a proxy in front — a Caddy with forward-auth, for example, is the instance's — or a feature such as `tailscale serve`, on the person's machine. `at-deploy` does not manage the private network and does not read its state.

- **The container sees the Working Folder, mounted at the same absolute path it has outside.** That is the environment's only volume: the app's database stores absolute paths, and without the same path inside the container every row of the library would point at nothing. The container runs what the folder is, and nothing of the machine beyond that volume is reachable from inside. The folder keeps being the source, and `down` does not touch it. **And AT does not repair the folder**: a state path with the wrong shape — a file where the service mounts a folder, a folder where AT writes a file — is a **spoken REFUSAL**, with the path and what it should be, and never a silent repair; the path may be the person's, and AT does not touch what is not its own. The check comes before any boot, because a boot that cannot succeed does not get to start.

- **The gate secret is neither drawn nor copied by AT.** The instance's infrastructure writes it, in `App/gate`, inside the Working Folder that is already mounted. `at-deploy` only hands over the `AT_GATE_FILE` variable, pointing at that file when it exists, and the WebApp reads it from there (item b). Beyond the folder, `up` hands the WebApp the keys derived for the WebApp itself and for the vault — one per scope, derived from the Main Key when the boot has it —, and the Main Key itself never gets into the container.

#### b. Identity from outside (required)

- **AT does not install or run an identity provider.** It has an authenticator of its own — Forms and Basic, with the credential hashed in the actor's row —, and, when the identity arrives from outside, it comes from the instance's infrastructure: a proxy in front of AT that has already proved the person, by OIDC, by forward-auth or by whatever means the instance chooses. A provider such as Authelia, with forward-auth, for example, is the instance's. AT comes in behind it as one more app, not as an exception.

- **What AT reads from that identity is the header of whoever arrives**: the name in `Remote-User`, and the groups, the name and the e-mail in `Remote-Groups`, `Remote-Name` and `Remote-Email`. An identity is only valid with the right `X-AT-Gate` header: the proxy puts it on every request that carries an identity, and AT checks it against the gate secret. Without it, the name is a header somebody wrote, and it is refused.

- **The gate secret is only READ.** It comes from `AT_GATE_FILE` (a path) when the environment hands over a copy, or from the `App/gate` file of the Working Folder. AT does not draw it, does not write it and does not rotate it. **It fails closed**: without the file, or with it empty, there is no secret, and AT refuses the identity the header says it carries — and the refusal is said out loud, not silent.

- **The name that arrives is looked up among the folder's own actors.** Who is an actor belongs to AT (§4): the identity from outside proves the person, and the actor's row says their role. A person with no actor row gets in through no identity at all. AT does not keep nor write the credential the proxy proves — that one belongs to the instance.

#### c. Install the WebApp as a container (required)

- The WebApp, the main way of using AT, is installed as a container. It aims to reduce the blast radius in a compromised web application.

- **The WebApp answers on the container's network, and the instance's proxy reaches it by name.** This is measured and not a preference: an app listening on its own container's loop is reached by nobody — the published port lands on the container's network address and finds nothing there, and the proxy is another container, whose `127.0.0.1` is itself. So the app listens on the container's addresses, and what keeps that from being an exposure is the gate secret (item b): whoever reaches it and brings no secret is refused with `403`.

- **The environment's network is one, and what decides a service's place in it is who it has to talk to.** A container's `127.0.0.1` is itself and nobody else, and two networks do not reach each other at all — measured, no route and no name. So the instance's proxy and the WebApp have to be on the network the two share, and that network belongs to the instance.

- **The WebApp's port is the one AT serves by default, and AT does not publish it.** Exposing moves the address the person reaches, never the one the WebApp listens on — and who reaches it is the proxy, on the network the two share, or nobody at all.

#### d. The spelling and grammar checker (a process of AT)

- AT's default for text correction is LanguageTool, today the tool that fulfils the `spelling-checker` service (§4). It serves to underline errors on the editing screen and for the chat's text correction. Quite useful.
- **The chat's correction is case and accent only.** When creating by sentence, prose text gets its initial capital and, with the service up, only the findings with a single suggestion that are the same word once case and accents are folded (`nao` → `não`). A swapped word, several suggestions, acronyms and names already in capital letters stay as written; with the service down, the text goes on with the capital only. The editor corrects nothing by itself yet.

- **It is not a container, not even on this path.** The checker is a process AT itself brings up, like gitleaks: `at-cli webapp` unpacks it into `App/services/spelling-checker/`, starts it on `127.0.0.1` on a port it chooses and remembers while the checker lives, and takes it down when the WebApp goes down. It holds on both paths, and `at-deploy` does not orchestrate it.

- **Vendorized with a minimal JRE.** What travels is a single tarball, built by `python3 -m release.spelling_checker`: a JRE cut with `jlink` (Temurin 21) and the LanguageTool 6.6 server, with English and Portuguese only. Both origins have their `sha256` pinned in `at/vendor/spelling-checker/manifest.json`, and AT refuses to unpack a tarball that does not match the manifest's pin. The tarball is not versioned: `python3 -m release.fetch` builds it (calling that same generator) when it is missing, and `release.build` requires it before packing. The checker runs offline: a local server, no n-grams and nothing uploaded. The price is size: the tarball is about 105 MB (the release grows by that much) and takes about 160 MB unpacked in the Working Folder.

- **Warmed on the way up.** LanguageTool loads a language's rules only on its first query (seconds), so once the checker is up the WebApp sends, in the background, one throwaway query per supported language, and the chat's first correction does not pay for it. The warm-up never blocks the boot, never writes anything and fails silently.

- **Unavailable never takes anything down.** With no tarball for the platform, one that does not match its pin, or a process that does not start, AT goes on and says one line; whoever asks the checker gets "unavailable". Today the tarball exists for Linux x64 only; on Windows and macOS the checker is unavailable ([paths](paths.md)).

- This is the checker of the **person's text**, at run time. The checker of the repository's documents is another one, and it is a development tool ([derivation §2](derivation.md)).

#### e. Private network (outside AT)

- AT does not install, configure or read the private network. Here it is relevant, because it lets multiple devices talk to each other: if the WebApp runs on your personal machine, the private network makes it securely reachable from your phone, anywhere. Here I am using Tailscale. It is proprietary, but it avoids needing a server in the cloud. Headscale support in the future. The choice belongs to the instance, and AT only says which address it listens on.

#### f. Notification: the PWA's Web Push (no container)

- **The notifier is not a service of the environment: it is the PWA's own Web Push.** AT's notification is the browser's — the PWA's service worker subscribes to the *push service* (FCM on Chrome/Android, Mozilla on Firefox), and the operating system draws the alert. There is no container to install, no account to create, no topic to configure and no second port to separate.

- **Whoever fulfils the `notifier` service (§4) is `at/core/push.py`**, inside the `at-cli` that serves the WebApp, on BOTH paths. It draws the **VAPID** pair (P-256) in the folder — `App/services/push/` —, keeps the subscriptions the browsers send, and encrypts each alert with `aes128gcm` (RFC 8291) and the `ES256` JWT (RFC 8292) on delivery to the push service. The private half never leaves the folder; only the PUBLIC key travels to the page.

- **The page never holds a secret.** To subscribe it asks for the public key (`/api/push/key`) and returns the subscription (`/api/push/subscribe`); the alerts it lists come from inside, from the route `notifier:read` covers (§4), and never from a credential the browser keeps.

- **The phone reaches no port beyond `443`.** It opens the same `https://<name>` as the site, installs the PWA and turns notifications on in Settings; from then on the one talking to it is the browser's own push service. The only port leaving the machine is the site's.

- **Delivery is best-effort.** An alert that did not go out is not an exception the clock's round has to survive by name; a subscription the push service retired (`404`/`410`) is dropped rather than insisted on, and the alert repeats on the next pass.
