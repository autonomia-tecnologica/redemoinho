# 7. Container path: the steps [normative]

### Configuration steps

- The steps below are the container path. They are not a requirement for using AT: without them, what one has is the hosted path (§6), which is also supported. "Required" here means required for this path.

#### a. Create the container environment (required)

- This is the main switch of the environment. The person needs Podman installed. **`at-deploy`** checks whether it exists and, if it does not, offers the two ways out: install Podman, or continue on the hosted path. It does not install Podman on its own. From there on, **`at-deploy` orchestrates the environment and the services**, which come up as containers from pinned images.

- **The environment is a second artifact.** The whole of §7 — Podman, the VPN, the DNS, the gate's containers, the edge's Caddy, the switch between the two paths and the only elevation in the product — lives in `at-deploy`, and `at-cli` keeps the folder and the app: it reads the same Working Folder and serves it with the deploy tool absent, refusing the Forms on the container path and closing when the gate falls. The boundary between the two is the folder's **state** and not an API — both read it, and the deploy tool is the one that writes the environment's (`App/services/`, the pins, the gate secret) — and the shared core (paths, `i18n`, files, the table engine) is one source and not two. It is why `at-cli` can promise, by what it is, that it never asks for administration permissions: the code that asks is not in it.

- It is a complex function with a lot of room for error and for a security failure. The security decisions around it are in [Security](rules.md#security).

- Podman is the choice for containers. `dnsmasq` and Caddy are the first services. The first to customize the access urls and the second to publish AT, now in a container, for the isolation.

- **The site is a NAME, and the DNS of the environment is what answers for it.** `at.local` is the environment's domain, and the services that are reached by a name hang theirs under it: the AT site keeps `at.local` itself, and the notifier of §7f answers at `ntfy.at.local`. A subdomain and not a path of the site's, because it was measured: the notifier's own clients do not work under a path. **And AT's CA answers at `cert.at.local`**, the third name and the only one with no service behind it: what answers it is the edge itself, serving out of a file the `root.crt` it issued, because whoever has to trust the certificate is a device that does not read the machine's disk — it reads a URL — and until then has no way to fetch it. **It stands outside the gate**, and by the same measurement that took the notifier out from behind it: whoever arrives there does not trust the certificate yet, and a question answered by redirect would be answered by the very certificate the CA would have to sign. The first visit still asks for the click-through, and that is inherent: it is TLS without a trusted CA. `dnsmasq` answers all three with the address the edge is actually at — the private network's when there is one (§7e), the loop when there is not — so the network decides WHERE, and never what the names are. A name, and not the loop, because of two measurements: the gate refuses a cookie domain without a dot that is not an IP, and TLS needs a name to put in the SNI — a client connecting to an ADDRESS sends none, and the edge answers the handshake with an error because it has no certificate it can serve. What the person types is the name, so the machine has to use that DNS. **And `dnsmasq` is published where the edge is** — the private network's address when there is one, the loop when there is not (§7e) — and not on the loop alone: whoever resolves the names from outside the machine, another device's browser or the phone, cannot ask a service that only answers inside it. That address is the one the private network's DNS is pointed at.

- **AT's CA goes to the store of the browser ON this machine through a word of `at-deploy`.** `cert.at.local` solves the device that does not read this machine's disk — the phone, another computer's browser —, and the local browser is another problem: Firefox does not read the system store, it has its own NSS, one per profile (`cert9.db` inside each), and Chromium reads `~/.pki/nssdb`. What writes to both databases is `certutil`, which comes from the `nss` package, and that is what the word uses: **`at-deploy ca install [<target>]`** puts the CA in both stores that exist, and naming the target — `firefox` or `chromium` — narrows the act. **`at-deploy ca uninstall`** takes it back out by the same nickname, because a store that only grows is a store nobody audits. Both databases are the person's OWN files, so the word asks for no elevation at all: **the system store stays out**, and not by oversight — it would be the second entry in §3's closed list, and Firefox does not read it anyway. With no `certutil` on the machine, `at-deploy` installs nothing: it says the two ways out — install the package and run again, or import the CA by hand from the certificate screen, since it is within reach by name —, the same shape Podman follows. The browser's first visit still asks for the click-through, and that is inherent to having no public CA; what the word delivers is the warning going away after that, with no cable and no `scp`.

#### b. Install the identity provider as a container (required)

- AT has an authenticator of its own, and on the container path it is the gate: an external identity provider, here Authelia, in front of everything. It becomes responsible for the authentication of all the services existing here, and AT comes in as one more app — not as an exception.

- Authelia speaks **OIDC** with whoever speaks OIDC, and **forward-auth** with whoever does not. Series-manager, Movie-manager and Indexer do not speak OIDC, and it is forward-auth that gives them the same experience: one login at the portal, the cookie holding for all. AT does not speak OIDC with it either: it comes in through forward-auth, like the others.

- The split is: **who** is an actor belongs to AT, and **how** it is proved that it is them belongs to Authelia. The `actor` table (§4) holds identity, role and the hashed credential — and on the container path whoever uses the Authelia credential is Authelia.

- What Authelia **is not**: a login provider with Google. It does not play the relying party role, and that is a decision of the project, not configuration. Login with third parties is not part of AT.

- Here there is no authentication with AT's face. The portal is Authelia's, and what AT does is ask it to be as neutral as possible, so as not to look like what it is not (§5).

- What AT demands from whoever arrives with an identity is the **gate secret**: a value drawn by `at-deploy` at installation, written into the Caddyfile it generates itself, attached by Caddy to every request carrying an identity, and refused to whoever does not bring it. It is the M2M between Caddy and AT's WebApp, and Authelia never sees it. The file is the folder's state, so `at` reads it too — on the container path it is what makes an identity an identity, and the deploy tool is only what drew it.

- **The folder's own people are what the gate proves, and `at-deploy` is the door that keeps them.** Who is an actor belongs to AT (§4) and how it is proved belongs to Authelia, so changing a credential is one act over both: `at-deploy services credential <name>` writes the credential into the actor's row — hashed, as the Forms and Basic already prove it — derives the `users.yml` from that same row, and brings the provider up again, because Authelia reads that file at START and a derivation rewritten under a standing container is a derivation nothing proves. A person with no credential is not in the file, and giving them the first one is the same act.

- **The restart does not evict whoever is already inside, and that price is declared.** The session secret is drawn once and kept in the folder, and it is what seals the session cookie: the same value across a restart keeps every session that was open, and the registry those sessions live in is the folder's too. So a credential changed because it leaked leaves the sessions it had opened standing until they expire — and the way to end them is a new session secret, which ends every session in the folder with it.

#### c. Install the WebApp as a container (required)

- The WebApp, the main way of using AT, is installed as a container. It aims to reduce the blast radius in a compromised web application.

- **The WebApp answers on the container's network, and the edge reaches it by name.** This is measured and not a preference: an app listening on its own container's loop is reached by nobody — the published port lands on the container's network address and finds nothing there, and the edge is another container, whose `127.0.0.1` is itself. So the app listens on the container's addresses, and what keeps that from being an exposure is the gate secret (§7b): whoever reaches it and brings no secret is refused with `403`.

- **The environment's network is one, and what decides a service's place in it is who it has to talk to.** A container's `127.0.0.1` is itself and nobody else, and two networks do not reach each other at all — measured, no route and no name — so the Caddy (which proxies to the WebApp and asks the gate about every request), the WebApp (which asks the gate whether its portal is standing) and the gate stand together. The DNS is the one service that talks to nobody, and it is the one service on the environment's DMZ, where it cannot reach the WebApp.

- **The WebApp's port is the one AT serves by default, and it is not published.** Exposing moves the address the person reaches, never the one the WebApp listens on — and who reaches it is the edge, on the network the two share, or nobody at all.

#### d. Install the spelling and grammar checker as a container (optional)

- AT's default for text correction is LanguageTool, today the tool that fulfils the `spelling-checker` service (§4). It serves to underline errors on the editing screen. Quite useful.

- This is the checker of the **person's text**, at run time. The checker of the repository's documents is another one, and it is a development tool ([derivation §3](derivation.md)).

#### e. Install a VPN (optional)

- AT allows configuring a VPN. Here it is relevant, because it allows creating a private network so that multiple devices talk to each other. So if the AT WebApp runs on your personal machine, it becomes securely reachable from your phone, anywhere. Here I am using Tailscale. It is proprietary, but it avoids needing a server in the cloud. Headscale support in the future.

#### f. Install the notifier as a container (optional)

- With everything configured, the cherry on the cake is `ntfy`, today the tool that fulfils the `notifier` service (§4). The configured reminders can be notified directly as a Push Notification, and it is through it that the approval of a demand that passed the risk threshold arrives.

- **The notifier is the one service of this section that does not go behind the gate**, and that is a measurement and not a preference: the gate authenticates by redirect and by session cookie, so a headless phone app takes the 302 and never connects — measured, `subscribers=0` behind Authelia and `101` without it. Its authentication is the per-topic token ACL of [the container path](paths.md#container-path). The decision is recorded in [Security](rules.md#security).

- **AT publishes to it with a credential of its own, delimited to the topic.** The scope §3 asks of whoever reaches AT applies here in its mirrored form, and it is measured: with the account granted `write-only` on the topic, the token publishes with a `200`, refuses any other topic with a `403`, and cannot read its own back either, with another `403`. AT makes it when the environment comes up — the account, the scope and the token, through the notifier's own `cli` inside the container, with the password on the command's input and the token out of its output, never in the argv — and keeps it in a `0600` file beside the state of that service until the `secret` table takes it over.

- **The other end of the same ACL is the person's, and the door is `at-deploy services phone`.** The phone does not read with AT's credential, nor AT with the phone's: the account is another one, with `read-only` on the same topic, and it is born when the person asks for it — the phone is not the machine the environment runs on, so it is not a thing bringing the environment up gets to decide. The token is drawn by the notifier, kept at `0600` beside AT's, and **printed once**, because there is no road to a phone except the person's eyes; a second run names the file and never the value. A copied folder carries both ends, and that is what makes it able to publish and to read again (§3, the backup promise).

- **The phone reaches the notifier by its NAME, and the certificate is AT's own — imported into the APP, not into the device.** The road is `https://ntfy.at.local`, on `443`, with the certificate the edge issues per name (`tls internal`), and it is the same port as always: never another one. **Measured, and it is what decides the shape:** AT's certificate comes from a local CA, and a modern Android app **ignores the CA the person installed in the system** — the one that trusts is the app, and the ntfy app has certificate management of its own, with a self-signed certificate supported since v1.22.1. So what the person does on the device is import **AT's CA** — the `root.crt` the edge keeps inside the Caddy's state folder — into the app's own certificate management, and not into the system store. The same goes for the name: the device has to resolve `ntfy.at.local` on the environment's DNS (§7a).

- **The `phone` door PROVES the read, by the name, at the end of the act.** A token kept in a file is not a phone that reads, so the act asks the edge for both halves: with the phone's token the topic answers, and with no token at all it refuses. A `200` to whoever arrives without a token, or a road that does not answer, is an unproved read — and the act does not close, the way `notify` does not close when the alert does not go out. The token STAYS: it was drawn, and what did not close is the read.

- This is where the first graded functionality comes in: its levels and what each one costs live in [functionalities](functionalities.md).
