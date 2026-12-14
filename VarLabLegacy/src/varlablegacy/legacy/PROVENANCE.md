# Provenance of `varlablegacy.legacy`

Copied 2026-12-14 from `E:\Claude\Migrate\Cyber` `src/newcalc/` at commit `ccc6c99877bcec65811c491438f31aa00ecdef93` (clean tree), per
`VarLabLegacy/docs/COPY_MANIFEST.md`. Bytes and line endings kept; in `.py` files only `newcalc.` imports and
module paths were renamed to `varlablegacy.legacy.`; the three partial files have the manifest's cuts.
sha256 is of the source file in Cyber.

| File | Status | Source sha256 |
|---|---|---|
| `__init__.py` | kept | `d091798a58b7b9b28c1e497efd2422096a168565255bd1dbc6df756fb30a0e17` |
| `adapters/__init__.py` | kept | `0c6b4ed6322e16c0ee39afa8b000ad1c0bdd6a9cd63672ebe1e23f0c42cddaa7` |
| `adapters/config_files.py` | kept | `9e5e9548c16d577bfda29af406c34e82a579792b5baf1c35d3fd8f3f97354f70` |
| `adapters/db.py` | partial | `7cbb9498dee507c24812af46604f6d58d90adcee81a8828eb3b57e9ebeb40edb` |
| `adapters/output_archive.py` | dropped | `` |
| `adapters/parquet_store.py` | kept | `3fee94a3871d8a6d483ae1d9cbf64f97cdf7d1ab0aa65724a50154ababfd40ed` |
| `adapters/state_store.py` | partial | `75dd127630e648454e76a51afe74fadb9e9578edb5151b661b46ddf6f8ae1985` |
| `api.py` | partial | `94794cfbb55c32b585fc73dcb86f894ac25542c54f1a06eabec40d47c190d467` |
| `config/MasterVariableLists/OZGreyhoundRacing.csv` | dropped | `` |
| `config/MasterVariableLists/OZHarnessRacing.csv` | dropped | `` |
| `config/MasterVariableLists/UKGreyhoundRacing.csv` | kept | `abb07d5734a3090b3c99e94390d862349d8f5fc0ecb2a7b48cc901d86e426076` |
| `config/MasterVariableLists/USGreyhoundRacing.csv` | dropped | `` |
| `config/MetricList.csv` | kept | `33223fdd1ca89a2f557ae86dbb4f581b36927d793f1b52aba42f2fcbbca6b3ba` |
| `config/__init__.py` | kept | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `config/competitor_calls.csv` | kept | `384f0612950de5597c026383d5241b7fd26ddd41ecccff26d8d4bce8ec60483e` |
| `config/delta_calls.csv` | kept | `870305eebb70a6b1aa648c9be1057bdc78a6954ffd1425b6be2f8297d9042dbd` |
| `config/distance_group_splits.csv` | kept | `08d537fa429978b566e10ff38713ef9496a01a71fa1b2fb11f5a9f7c8496cbe7` |
| `config/gpr_ratings_calls.csv` | kept | `957f398a5c979dfaf055690c39c5ba93036a1de0e383860c83e6879fb3a3bd66` |
| `config/head_to_head_calls.csv` | kept | `793c3aca5b6939e6d5eaa3b85a7fc1ce4a5599828869157444056f5482655a32` |
| `config/historic_calls.csv` | kept | `6a4071203155019fed92ee0e2d3d303ee77f34746f287f7e781170503d8f71fd` |
| `config/matchup_ratings_calls.csv` | kept | `a08aab86d89a8c63f32e1b1328056b05faab9861960f065abe62103a18bfe61e` |
| `config/normalised_positions.csv` | kept | `4561f9dba6e6a8f5d86aa63e4046fba8cec80126f5c4fa29f6c339eaecb2a022` |
| `config/run_ratings_base_vars.csv` | kept | `5c6678d9fa60c8cc06b9ee728a16782ff09e51929147c565f3a56316fe18bb46` |
| `config/run_ratings_calls.csv` | kept | `2a8f4395b8349d6b69f021b2b15e43eee9cd9082bb24efb850d4e701e6b166bb` |
| `constants.py` | kept | `c7641b4b021207615791d10a3dca84539b93c17473f78dc900d94e801b32918a` |
| `context.py` | kept | `071400359d1f6cb6f6c5ad6171b8424a9f4830f90b9b43141ca9189235ca6d25` |
| `families/__init__.py` | kept | `72374880afc4e2625e4f90c0f839b5e942d5bf29eb1c7fb2848843ff31faf11c` |
| `families/base.py` | kept | `50896d5ec0b8b2d28842d3948c76854b8b347e0d76337c828000a1e37348bca9` |
| `families/competitor.py` | kept | `fa2f78feae71d64e27a0830ed6fe51e98c3e123079a6a080dbdba8c5975c488a` |
| `families/days_since.py` | kept | `9f9263d6cf3ec3b6a426aedd1641a60c361923b257c0e75936a4810ccb3871b9` |
| `families/delta.py` | kept | `0c2f4dab3dfbab189633aaf1fcc9e2bf362c7fe1df423ca23b8ecfcd472d4000` |
| `families/head_to_head.py` | kept | `d2ef440a09e2c3028e91f162e3de57c131acc87bd5537a8e58028ad5e453b5dc` |
| `families/historic.py` | kept | `3db33901b6962308b1b85d6ca588126f6433055323f71dad6e70bb1f85d5bd8f` |
| `families/historic_derivatives.py` | kept | `47a23c8063f24a337ae8d4882fe105f69fc08b3e38c7c047fc7b16bd75354236` |
| `families/inputs.py` | kept | `205d2a3739dd6eed512bf6bad08ec676b036150e9db3c0f9814013368b4f89e8` |
| `families/outcome.py` | kept | `aee21ae290af0de63a4d2caaee2b18bb5c3a13fa490599ae3df1b01b1f7dc420` |
| `families/pending.py` | kept | `4d6d8e259fb464392a803d585cff264d4128964117a7d46432e67867cd18559d` |
| `families/price.py` | kept | `14d7eb4f28d040312c62a637122876bbc8fb6064dc44fc5aa6b49d92b1b98002` |
| `families/ratings.py` | kept | `e8a677951ecaae0db4b6bbdaeebdcb4669d38be7b7b2cd650fb93a539d488fd0` |
| `families/ratings_tasks.py` | kept | `df3f19182c17c2b8f5e744fae3cdc4d597ed17fb45538a634af70f7c658db6f9` |
| `grammar/__init__.py` | kept | `206831b1d85b781a73d85cae0910342deb0daf8f24c585f8645e34972e2df0dd` |
| `grammar/family.py` | kept | `6f09eb8d58ae40e19dec2bf787abc4bc00a861cdf1c9f1de87cddc437270c481` |
| `grammar/registry.py` | kept | `e83f9e7304aeba42f029364593eed55dde6a185e30f7de4d787c953336666b1c` |
| `grammar/types.py` | kept | `02fce6a58d091fa6bd9bdb55537d11b6ca6aeabd64c15183498c7a13a3b8f6a5` |
| `kernels/__init__.py` | kept | `eed621fce64889e1f2f43c004c46e6382d34e62f96424b433a5ff510448c9505` |
| `kernels/agg_engine.py` | kept | `6190d58af3e59c8e9e9166f76072d85fd6bb41dba9d2a779d5151ee2dbd6fb83` |
| `kernels/aggregates.py` | kept | `5e9f2b60499642605a5092e57a2557e1c9be60125e66e6eafb1301f14e309508` |
| `kernels/all_time.py` | kept | `3e74b47612371d947810f0989d0bbdf1b9174475b67ccbd11570c4ab48033e7a` |
| `kernels/base.py` | kept | `89362c1f753a96125bc84f5e417411bfa83c0100a433a2a25f1e842021e4f030` |
| `kernels/competitor.py` | kept | `afa3f8d3eddfe2a225baea01dea144b042a8b9f70fca34cf16237da897b5c28a` |
| `kernels/date_limits.py` | kept | `002b1e04fc07f47a67dcea501ec1732826d19d532cf1700bbedced02c8977ac9` |
| `kernels/days_since.py` | kept | `57c13237846cef56d454d36ad92aeb5e3688ae94853c3d5d6962082ed9f8f578` |
| `kernels/delta.py` | kept | `44c897577444c5435c3875b6d5c1bb46d9d7315ccf8fb7a65328e56653175c8c` |
| `kernels/dtypes.py` | kept | `fad14ffa9088235080c7b790dc2237d9d1acaa8149efbf5d4d30123adb9fbdf2` |
| `kernels/gpr_ratings.py` | kept | `bf0c62eee94bc5a0b8780cc952d4ea65ec951b89f1925c10c2a66ec134f5ba3e` |
| `kernels/head_to_head.py` | kept | `e901378d20f1ca4861dc92cee374c047e5005a827de5cd0d0a6d6adfe965bc42` |
| `kernels/lsmr_legacy.py` | kept | `7f2e4a2871b9a99149c1ac098d14d0a81d5f9497be0c05cdcd9e747765e12b3f` |
| `kernels/matchup_ratings.py` | kept | `42db855a22a6c847d385340025ba17de709ac3ca82e91a6cc3c34eebec80e9cd` |
| `kernels/normalise.py` | kept | `88e6f046908fe44243825ee2ef28d6b117602aedaebe9bb0d7660e251a8ad788` |
| `kernels/numerics.py` | kept | `945450a9b71fb25d2803b4fb3e7fa80f93ec9d4f18ff9196f753652b3ca3a2ca` |
| `kernels/outcome.py` | kept | `51fc2a467bfe33e5e313ab1500a90f9006fbc1536fca762c24b4e1db617bc951` |
| `kernels/positions.py` | kept | `07ee2d2db32d23b646b288b8c631c2cd341990eb6d20d70a006c8a729653185f` |
| `kernels/price.py` | kept | `4d1c2b299d326c800695a8b8ad51ab5d996fc99b70b6d67893c514dc35e4ea6c` |
| `kernels/run_ratings.py` | kept | `dd6a0e92d1bf77d0f9e2c13e909dc02c8a0744a62eb5d145542cdeb6b4ae85ef` |
| `kernels/update_cell.py` | kept | `05afb73fff07bbd0feac3cd5740b655c98628331b59d1924220ddd1facf0282c` |
| `plan/__init__.py` | kept | `b1996a1649fe99dc77166cf6de1bf826bbf274f3e7130015c8e8d698d830cd1c` |
| `plan/batch.py` | kept | `ce921c145b0502ed8fa57ac786a97339f5ef811d27c3c73eec2930a3028daac4` |
| `plan/output.py` | kept | `69e66ec8ea64f569de02ccffcde703a2e68924a62b77e8997750ec1d32186c0e` |
| `plan/planner.py` | kept | `e2c70414baa0132bbb3bef52f53fec3c72ae7c35d3eeee2703304ccb8e6249de` |
| `plan/ratings_pool.py` | kept | `8f3d2f7325a813266073c807b93732f7fd7c246e6c6865c74f02aea41248e901` |
| `plan/roll_forward.py` | kept | `78a6900ba8c75b03ab48729817ce4c2b42facde30ddf37056edfdcb00bc1ee5c` |
| `plan/runner.py` | kept | `9b4bf094d030e2249769c38d1d51376b40fa185cc002a7b01db8a17b5e38d812` |
| `plan/var_records.py` | dropped | `` |
| `py.typed` | kept | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `run_control.py` | kept | `49556e375b825686488fc5d764fc38d9f7af2e37f3e040cfa606d4e0cb334d56` |
| `runconfig.py` | kept | `adeb50dae722b4730e145b58f8d0cdf79e959af88ebb8aa12365c46b0c5673cb` |
