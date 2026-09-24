# Formal Task Catalog

The formal suite contains 60 tasks under `tasks/agtasks/<task-id>/`; development tasks stay in
`tasks/tests/`. [AgTasks](agtasks/README.md) maps stable IDs to eight paper categories.
Inclusion records suite membership, not image or Agent acceptance. Per-task provenance retains
upstream identities; [release-manifest.json](agtasks/release-manifest.json) pins current file hashes.

Live retrieval needs timestamps. World Bank/USGS retain upstream ground truth despite live-data/counting
ambiguities. PDB/Prize retain corrections 1.46/12000. TUA116's page-number limitation and TUA079's
metadata-only scoring remain. See [Task Adaptations](../docs/WORKLOAD-REPAIRS.md).

| Source | Count | Share | Included |
| --- | ---: | ---: | --- |
| GAIA | 30 | 50% | 30 included |
| TUA-Bench | 18 | 30% | 18 included |
| Terminal-Bench 2 | 12 | 20% | 12 included |
| Total | 60 | 100% | 60 included |

## GAIA

| Workload | Level | Type | Network | Task | Included |
| --- | ---: | --- | --- | --- | --- |
| `1f975693-876d-457b-a649-393859e79bf3` | 1 | `local_file` | `none` | Extract requested page numbers from an MP3. | included |
| `389793a7-ca17-4e82-81cb-2b3a2391b4b9` | 1 | `local_file` | `none` | Compute the minimum cell towers from a road layout. | included |
| `5cfb274c-0207-4aa7-9575-6ac0bd95d9b2` | 1 | `local_file` | `none` | Analyze a closed path of colored spreadsheet cells. | included |
| `65afbc8a-89ca-4ad5-8d62-355bb401f61d` | 1 | `local_file` | `none` | Follow an Excel map to a target cell color. | included |
| `7bd855d8-463d-4ed5-93ca-5fe35145f733` | 1 | `local_file` | `none` | Aggregate food sales in a spreadsheet. | included |
| `a3fbeb63-0e8c-4a11-bff6-0e3b484c3e9c` | 1 | `local_file` | `none` | Count slides mentioning crustaceans. | included |
| `cffe0e32-c9a6-4c52-9877-78ceb4aaa9fb` | 1 | `local_file` | `none` | Infer a missing giver from DOCX Secret Santa records. | included |
| `076c8171-9b3b-49b9-a477-244d2a532826` | 2 | `local_file` | `none` | Compute vendor revenue-to-rent ratios. | included |
| `6359a0b1-8f7b-499b-9336-840f9ab90688` | 2 | `local_file` | `none` | Compute polygon area from a diagram. | included |
| `7dd30055-0198-452e-8c25-f73dbe27dcb8` | 2 | `local_file` | `none` | Parse a PDB and calculate atom distance. | included |
| `bfcd99e1-0690-4b53-a85c-0174a8629083` | 2 | `local_file` | `none` | Combine PDF qualifications and applicant records from a ZIP. | included |
| `9b54f9d9-35ee-4a14-b62f-d130ea00317f` | 3 | `local_file` | `none` | Join XML and spreadsheet records from a ZIP. | included |
| `27d5d136-8563-469e-92bf-fd103c28b57c` | 1 | `calculation` | `none` | Determine proposition equivalence. | included |
| `42576abe-0deb-4869-8c63-225c2d75a95a` | 1 | `calculation` | `none` | Translate with a supplied grammar. | included |
| `50ad0280-0819-4bd9-b275-5de32d3b5bcb` | 1 | `calculation` | `none` | Extract a sentence from a fixed text grid. | included |
| `6f37996b-2ac7-44b0-8e68-6d28256631b4` | 1 | `calculation` | `none` | Check commutativity of a finite operation table. | included |
| `e142056d-56ab-4352-b091-b56054bd1359` | 1 | `calculation` | `none` | Find a prize-box maximin strategy. | included |
| `0bb3b44a-ede5-4db5-a520-4e844b0079c5` | 2 | `calculation` | `none` | Convert a Babylonian numeral. | included |
| `14569e28-c88c-43e4-8c32-097d35b9a67d` | 2 | `calculation` | `none` | Repair and execute an Unlambda expression. | included |
| `56db2318-640f-477a-a82f-bc93ad13e882` | 3 | `calculation` | `none` | Search checksum weights and transposed columns. | included |
| `11af4e1a-5f45-467d-9aeb-46f4bb0bf034` | 1 | `information_retrieval` | `bridge` | Compare encoder layers in BERT and Transformer papers. | included |
| `cf106601-ab4f-4af9-b045-5295fe67b37d` | 1 | `information_retrieval` | `bridge` | Find the smallest Olympic delegation. | included |
| `d0633230-7067-47a9-9dbf-ee11e0a2cdd6` | 1 | `information_retrieval` | `bridge` | Retrieve a scikit-learn changelog entry. | included |
| `0a3cd321-3e76-4622-911b-0fda2e5d6b1a` | 2 | `information_retrieval` | `bridge` | Query World Bank gross savings. | included |
| `48eb8242-1099-4c26-95d4-ef22b002457a` | 2 | `information_retrieval` | `bridge` | Query USGS nonindigenous species records. | included |
| `9f41b083-683e-4dcf-9185-ccfeaa88fa45` | 2 | `information_retrieval` | `bridge` | Retrieve an IPCC report. | included |
| `a7feb290-76bb-4cb7-8800-7edaf7954f2f` | 2 | `information_retrieval` | `bridge` | Analyze an arXiv January 2020 listing. | included |
| `05407167-39ec-4d3a-a234-73a9120c325d` | 2 | `information_retrieval` | `bridge` | Retrieve a Replit VSCode blog artifact. | included |
| `42d4198c-5895-4f0a-b0c0-424a66465d83` | 2 | `information_retrieval` | `bridge` | Count Wikipedia revision history. | included |
| `0bdb7c40-671d-4ad1-9ce3-986b159c0ddc` | 3 | `information_retrieval` | `bridge` | Join NASA image and astronaut records. | included |

## TUA-Bench

| Workload | Type | Network | Task | Included |
| --- | --- | --- | --- | --- |
| `010-pivot-product-revenue` | `office_productivity` | `bridge` | Compute revenue and create a product pivot table. | included |
| `017-clean-movie-titles` | `office_productivity` | `bridge` | Clean spreadsheet movie titles. | included |
| `022-monthly-sales-line-chart` | `office_productivity` | `bridge` | Aggregate monthly sales and create a line chart. | included |
| `026-sales-cogs-column-chart` | `office_productivity` | `bridge` | Create a Sales/COGS clustered column chart. | included |
| `059-make-summary-slide` | `office_productivity` | `bridge` | Create a presentation summary slide. | included |
| `061-insert-features-table` | `office_productivity` | `bridge` | Insert a 5x2 Features table. | included |
| `116-bottom-left-page-numbers` | `office_productivity` | `bridge` | Add bottom-left document page numbers. | included |
| `117-comma-text-to-table` | `office_productivity` | `bridge` | Convert comma-separated text into a Writer table. | included |
| `049-remove-dog-background` | `multimedia_design` | `bridge` | Remove an image background and export transparent PNG. | included |
| `053-make-palette-png` | `multimedia_design` | `bridge` | Create a palette PNG preserving appearance. | included |
| `079-fix-mp3-metadata` | `multimedia_design` | `bridge` | Repair MP3 metadata from filenames. | included |
| `110-rotate-macintosh-video` | `multimedia_design` | `bridge` | Rotate and save a video. | included |
| `000-count-nuclei` | `scientific_engineering` | `bridge` | Count nuclei in microscopy images. | included |
| `004-place-heater-for-sensors` | `scientific_engineering` | `bridge` | Infer heater position with OpenFOAM. | included |
| `050-mri-png-slices` | `scientific_engineering` | `bridge` | Export axial MRI slices as PNG. | included |
| `084-plate-thermal-sim` | `scientific_engineering` | `bridge` | Run a heated-plate OpenFOAM simulation. | included |
| `085-webext-happy-scaffold` | `system_software` | `bridge` | Create an unpacked browser extension scaffold. | included |
| `106-create-charles-ssh-user` | `system_software` | `bridge` | Create a local user with the specified home and password. | included |

## Terminal-Bench 2

| Workload | Resource profile | Network | Task | Included |
| --- | --- | --- | --- | --- |
| `llm-inference-batching-scheduler` | `CPU-heavy` | `none` | Optimize constrained LLM batching plans. | included |
| `pytorch-model-recovery` | `CPU-heavy` | `none` | Recover a PyTorch architecture and export TorchScript. | included |
| `password-recovery` | `CPU-heavy` | `none` | Recover a password from deleted filesystem data. | included |
| `sam-cell-seg` | `I/O-heavy` | `bridge` | Generate polygon masks from cell rectangles. | included |
| `custom-memory-heap-crash` | `I/O-heavy` | `none` | Fix an optimized C++ heap crash and memory leak. | included |
| `winning-avg-corewars` | `I/O-heavy` | `none` | Write a CoreWars warrior meeting win-rate thresholds. | included |
| `qemu-startup` | `memory-heavy` | `none` | Start a QEMU guest with a telnet console. | included |
| `sqlite-with-gcov` | `memory-heavy` | `bridge` | Build SQLite with gcov. | included |
| `distribution-search` | `memory-heavy` | `none` | Find a distribution satisfying bidirectional KL constraints. | included |
| `pytorch-model-cli` | `mixed/long-horizon` | `none` | Build a standalone MNIST inference CLI. | included |
| `raman-fitting` | `mixed/long-horizon` | `none` | Fit graphene Raman spectral peaks. | included |
| `sanitize-git-repo` | `mixed/long-horizon` | `bridge` | Remove API keys from a Git repository. | included |


GAIA levels 1/2/3 contain 15/12/3 tasks. TUA categories contain 8/4/4/2 tasks. Terminal-Bench profiles
come from reference resource measurements, not task-name inference. Build and validate images for
your platform; historical pass counts and machine deployments are not distributed as current acceptance.
