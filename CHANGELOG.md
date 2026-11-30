# Changelog

## 0.1.0 (2026-11-30)


### Features

* add @node/[@branch](https://github.com/branch) registry and discovery ([f20f06a](https://github.com/Lorenzo-Gardini/vgraph/commit/f20f06a182c208c458410725eb65fdb68aa44131))
* add asyncio execution engine ([69aba00](https://github.com/Lorenzo-Gardini/vgraph/commit/69aba00f0326fef0186331846aef6a3f8b04c383))
* add FastAPI server with live run events ([14a039e](https://github.com/Lorenzo-Gardini/vgraph/commit/14a039e0cab00cdc3d7d6389aa66f6b26c96cd42))
* add graph topology analysis ([4ef250d](https://github.com/Lorenzo-Gardini/vgraph/commit/4ef250d728ce247f7d34ead63871ccf6df1fab60))
* add hot reload watcher and vgraph serve CLI ([db64ae6](https://github.com/Lorenzo-Gardini/vgraph/commit/db64ae6373b0cc99f85162a5bbe0baa9f918ae48))
* add load()/Graph API and examples ([9bb0ffc](https://github.com/Lorenzo-Gardini/vgraph/commit/9bb0ffc39a3012b2e39e0533eb64beba243433bc))
* add server views and run history ([5b6ec9c](https://github.com/Lorenzo-Gardini/vgraph/commit/5b6ec9cd2d3aad2e05f21b1eeb1e670e2f961dfb))
* add YAML graph model and JSON schema ([ff294e0](https://github.com/Lorenzo-Gardini/vgraph/commit/ff294e02bc48461de563873c13c1d513be50d3ae))
* compile and validate graphs ([9d43c55](https://github.com/Lorenzo-Gardini/vgraph/commit/9d43c5583b0d7e164781581e51e905f10e4fb80d))
* infer, skeleton and validate run inputs ([4143996](https://github.com/Lorenzo-Gardini/vgraph/commit/4143996e244fde5aa65c738408152023a27fb256))
* **ui:** add graph editor ([a1b9bc2](https://github.com/Lorenzo-Gardini/vgraph/commit/a1b9bc26ec76e75bf1b8aea4cbf2636ed068b3cf))
* **ui:** add live run view and node inspector ([22b6345](https://github.com/Lorenzo-Gardini/vgraph/commit/22b634551246c223f2c07d90d098b3e198c381f5))
* **ui:** scaffold UI and graph logic ([c309ae4](https://github.com/Lorenzo-Gardini/vgraph/commit/c309ae40193b1d3ae2d37081fad3b910528e3495))


### Bug Fixes

* check missing inputs per branch-exit scenario, not per path ([1c2f9d4](https://github.com/Lorenzo-Gardini/vgraph/commit/1c2f9d4103b7de94ee28dfc541d2e541afb86b0c))
* choose topology DFS roots so branch exits close loops ([6d07173](https://github.com/Lorenzo-Gardini/vgraph/commit/6d07173e2074500ebf2a256ac45427f450e708c1))
* **cli:** import module targets from the cwd ([fe25190](https://github.com/Lorenzo-Gardini/vgraph/commit/fe25190a72c092cdc07fe2a1df7d752bb1363593))
* depend on websockets so vgraph serve accepts WebSocket connections ([3fbd477](https://github.com/Lorenzo-Gardini/vgraph/commit/3fbd477c0390167981642420eb140e59dcd5c921))
* harden server reload, crashed runs, shutdown and graph writes ([39aab20](https://github.com/Lorenzo-Gardini/vgraph/commit/39aab20b3d59819934c1f4ca36fda917fcb30d44))
* keep third-party modules on hot reload ([6991d7b](https://github.com/Lorenzo-Gardini/vgraph/commit/6991d7b82e3ec00360ef17bd88568c7d2eb6a3bb))
* make the file watcher resilient to failing batches ([13695d3](https://github.com/Lorenzo-Gardini/vgraph/commit/13695d367015934b268a8b2b5ecbf0da30ccca5d))
* parse YAML null for optional run inputs ([5c9b96a](https://github.com/Lorenzo-Gardini/vgraph/commit/5c9b96a3718787715b9bf31ffa77b7e3d716c9de))
* reject ambiguous feedback producers; suggest fix for back edges ([130becc](https://github.com/Lorenzo-Gardini/vgraph/commit/130beccc0b7f00b6cba9bb35f1a3eef5cd642a35))
* reject duplicate YAML keys and report unreadable run inputs ([7460dc3](https://github.com/Lorenzo-Gardini/vgraph/commit/7460dc3e1f3883bcc0e5638017a774c54876a348))
* report broken module once in discover; avoid duplicate sys.path entries ([447e43e](https://github.com/Lorenzo-Gardini/vgraph/commit/447e43eb510b808ff6f5d24246aaa8b5e886030b))
* report malformed run inputs as input errors instead of a 500 ([348dd6c](https://github.com/Lorenzo-Gardini/vgraph/commit/348dd6cc457ae1f0e4e0eeafc8b0e75ca221d4e2))
* **server:** reject foreign Host/Origin ([df8de5e](https://github.com/Lorenzo-Gardini/vgraph/commit/df8de5eef8001313475672761f7d696b86db5ed5))
* tighten engine R2/R3 checks, missing inputs, bad returns and pass events ([770a596](https://github.com/Lorenzo-Gardini/vgraph/commit/770a59601f1462df60a9baab426e0fae990bb009))
* track examples/graphs by anchoring root-only gitignore patterns ([7599d17](https://github.com/Lorenzo-Gardini/vgraph/commit/7599d172bdda82f7fbbbb63808613b652647777c))
* **ui:** harden graph reload races and split editor state out of App ([e5d2ce0](https://github.com/Lorenzo-Gardini/vgraph/commit/e5d2ce0693eb18287c9bd89275e8b25001b176bf))
* **ui:** resync runs after reconnect ([0abf5dd](https://github.com/Lorenzo-Gardini/vgraph/commit/0abf5ddae14f9306c21bfd16de6069b08c168a9a))


### Documentation

* add documentation site and AGENTS.md ([297ef43](https://github.com/Lorenzo-Gardini/vgraph/commit/297ef437ad3f93e83210132841d6cf4c51198027))
* add implementation plan ([e6c2a5d](https://github.com/Lorenzo-Gardini/vgraph/commit/e6c2a5d3397f2ed4c908411538b701ea89788b40))
* add README with demo media ([cb48586](https://github.com/Lorenzo-Gardini/vgraph/commit/cb48586c714fc440960b71b648c259dab580adbb))
* add vgraph design spec ([bd83467](https://github.com/Lorenzo-Gardini/vgraph/commit/bd8346783da3a88797bee61a83e4c9686e144a84))
* correct join rule, skip reasons and input details ([b4b12ac](https://github.com/Lorenzo-Gardini/vgraph/commit/b4b12ac59715b0b6dc9dbea007904eb3034fdc55))
* explain which default a shared optional graph input uses ([5078a54](https://github.com/Lorenzo-Gardini/vgraph/commit/5078a54c1280f26bea49dfafc5ce6dd8c813a99d))
* mention missing-input skips in the join rule ([76a7a31](https://github.com/Lorenzo-Gardini/vgraph/commit/76a7a31c629d8d1f80cee6271570f26fdfc78ff5))
* state skip-reason inheritance exactly ([5676b67](https://github.com/Lorenzo-Gardini/vgraph/commit/5676b67c2168aa79a397130e3d238e7bf443b511))
* use absolute README links so images render on PyPI ([7622dbc](https://github.com/Lorenzo-Gardini/vgraph/commit/7622dbcad5a836fd359eb0ef21ffc73123cb60ee))
