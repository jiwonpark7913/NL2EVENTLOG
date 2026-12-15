# Final Native NL2EventLog method freeze

Native 1.2.5.dev9 was selected on 2026-12-13 UTC for the final paper experiments. The frozen [package](method/package/) contains the Stage 1–3 implementation, EEG metamodel, prompts and settings. This public snapshot preserves the exact package tree from the original freeze.

| Binding | Value |
|---|---|
| Original method commit | `6870810ce6a0d10a70ea1f227f4b9449469e3180` |
| Package Git tree | `1635a08ef4e3bc463f3eff198a897374d175ddf4` |
| Runtime source SHA-256 | `e01b5db096e7d096de5579c6cf591adc7bae5c91272be68d1e050888175552c9` |
| Prompt SHA-256 | `35fc0410e3fb375ae4e2917af64c8b2b9c56412fa4d239618282b8fbbac0670b` |
| Runtime settings SHA-256 | `bb89ad25dc493ae959509ac9e9ddbb508627234b65ae8e6f701543e89c94d45d` |
| Role schema SHA-256 | `c5908a3059f7d2850259227d439b2bf3a3dd94b37ff088b224ddbc63825059a3` |
| EEG schema | 9 |

Pin the public checkout commit and verify its package tree with `git rev-parse HEAD:method/package`. Compare the remaining identities with the output of `nl2eventlog.runtime.release_identity()` in the installed package. The bundled `freeze.json` and versioned execution specification document the earlier 1.2.3 release and are retained as part of the original Dev9 package tree. The table above is the Dev9 identity.

Stage 1 grounds event-definition interpretation in scoped source evidence. The method supports EEG-based revision and validated Partial Execution. Terminal Native failures produce diagnostics. The runtime rejects enabled legacy Direct extraction fallback and unknown Native recovery options.

Use the original Native 1.2.4 binding for its registered historical campaigns and comparisons. Its public package is available at the [previous public snapshot](https://github.com/jiwonpark7913/NL2EVENTLOG/tree/6899855b6741744f0cdfd94e552382b76deb6933/method/package).
