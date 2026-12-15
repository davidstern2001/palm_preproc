# Changelog

## 1.6.5

**Domains**

- The parent is centred on the child. Its origin used to sit exactly
  `buffer` metres west/south of the child, so all the slack from
  snapping to a PALM-friendly size (and from `optimize_parent`) ended up
  on the east/north side. The slack is now split between both sides in
  whole parent grid steps: opposite margins differ by at most one parent
  grid step, and none is smaller than the buffer. The child stays on the
  parent lattice. Example: a 504 x 600 m child with a 400 m buffer on a
  2 m parent had margins 400 / 408 m; it now has 404 / 404 m.

## 1.6.4

**Seasonal tables**

- `spinup_pt_mean` / `spinup_pt_amplitude` are converted for the formula
  PALM uses, `mean + amplitude x cos(solar zenith)`. 1.6.1 stored the
  monthly mean air temperature and half the daily range directly, which
  PALM would have turned into a spin-up about 1 K too warm with only
  ~60 % of the daily swing (checked against a run's spin-up log: 299 K /
  8 K gave a 300.2 K daily mean, +/- 5.0 K). An average August is now
  291.76 K / 7.94 K, reproducing 293.2 K +/- 4.95 K.

**Docs**

- README: "Before you submit a run" checklist.

## 1.6.3

**Seasonal tables**

- Water temperatures of lakes (1) and ponds (4) come from the ERA5-Land
  lake mixed-layer temperature for central Prague, monthly `min` / `ave`
  / `max` over 1995-2024 (Copernicus Climate Data Store,
  doi:10.24381/cds.68d2bb30); fountains (5) reuse the pond table. They
  were 298.45 K / 299.55 K all year: an average January is now 274.3 K,
  an average August 292.7 K. A modelled generic lake, not a measured
  pond. The river keeps its measured Vltava values; the open sea (3) has
  no table and keeps the pgem template's value. The "placeholder tables"
  warning is gone.

## 1.6.2

**Seasonal tables**

- `wall_inner_temperature`, `roof_inner_temperature` and
  `window_inner_temperature` follow the month instead of a fixed 300 K:
  the 21 C heating setpoint, or the EN 16798-1 adaptive-comfort
  temperature (0.33 x monthly mean outdoor temperature + 18.8 C) when
  that is higher. Derived from the air-temperature climatology in
  `seasonal.yaml`; 294.15 K in winter, about 298.6 K in an average
  August. The setpoint and formula should be checked against the
  standard's text.

## 1.6.1

**Seasonal tables**

- `defaults/templates/seasonal.yaml` carries a Prague climatology for
  1995-2024 from the Open-Meteo historical weather API (ERA5 / ERA5-Land,
  grid cell 50.088 N 14.476 E, central Prague), per month as `min` /
  `ave` / `max` of the 30 yearly monthly means:
  - `soil_temperature` and `soil_moisture` for the 8 PALM soil layers;
  - `deep_soil_temperature` below the soil column (2.93 m), from a damped
    annual heat wave fitted to the four layers;
  - `spinup_pt_mean` and `spinup_pt_amplitude` from the 2 m air
    temperature.
  The templates used to keep fixed winter values (279 K soil, 281.5 K
  deep soil) and a 299 K / 8 K spin-up all year. Water body temperatures
  are unchanged: Open-Meteo has no inland water temperature. Data by
  Open-Meteo.com (CC BY 4.0), based on ERA5 (Copernicus C3S).

## 1.6.0

**Processor topology**

- The chooser weighs grid points per core. In a nested run the domain
  with more points per core sets the pace and the other waits; ranking by
  core counts alone offered palmovka parent 432 + child 448 cores at
  82 000 vs 156 000 points per core, half the parent's cores idle.
  - `nz` is now worked out before the topology.
  - Per core count the best-balanced split is kept, per node count the
    fastest layout.
  - The recommendation is the fastest layout within 5 % of the cheapest in
    node-hours.
  - Each row of the table shows the load per core and an estimated speed;
    the recommended row is marked.
  - With `nz` unknown the old ranking is used.

## 1.5.0

**Run files**

- Spin-up radiation: the `_p3d` files get `radiation_scheme_spinup =
  'clear-sky'` (new setting `run.spinup_radiation`, default `clear-sky`).
  The dynamic driver's radiation starts at `origin_time`, so with
  `radiation_scheme = 'external'` and a 24 h spin-up PALM stopped in
  `radiation_init` (RAD0040, "does not cover the beginning of the
  simulation or spinup time"). Needs a PALM build with fix 1019, which
  makes the setting readable from `&radiation_parameters`; on older builds
  set `run.spinup_radiation: null` to leave the line out.
- The p3d templates use the current output names (`theta2_res`,
  `wq_sgs`, `tsurf_xy_av`, `rad_net_surf_xy_av`, ...). PALM renamed the 29
  deprecated entries at every start and logged a warning for each. The
  output files are unchanged: PALM already wrote the new names.

**Defaults**

- `project.output_dir` defaults to `'{name}'`, the project's own folder
  under `project.root`, as `template.yaml` always said. It was `.`, the
  root itself, where every project without an `output_dir` wrote over the
  others. Configs that relied on the old default now write to
  `<root>/<project.name>`.
- `run.wrf_date` defaults to the date of `origin_time`, as documented.
- `project.overwrite` no longer empties `import_process.log` (or any other
  `create_empty` aux file); the database import fills it. Copied aux files
  are still refreshed.

**Smaller**

- A `cluster.wrf_dir` that ends in a date folder is reported: pmeteo
  appends `run.wrf_date` as well, giving `<wrf_dir>/<wrf_date>/...`.
- The submit script no longer reports "1 placeholder(s) to fill" for a
  `<id>` in one of its comments.

## 1.4.3

**Correctness**

- The per-layer forms of `soil_temperature` and `soil_moisture` in
  `seasonal.yaml` - 12 rows of 8 layer values, plain or under
  `min`/`ave`/`max` - crashed the templates stage with a TypeError (the
  monthly lookup called `float()` on the whole row). Only 12 plain monthly
  scalars worked; nobody hit it because the soil tables were empty.

## 1.4.2

**Correctness**

- `~` is expanded in every path (`project.root`, `input.user_data.dir`,
  layer paths, masks, `project.defaults`, ...). pathlib leaves it alone,
  so `root: ~/palm/DATA` resolved to `<config folder>/~/palm/DATA`, no
  user layer was found, and the run stopped with "domain_from =
  'landcover' but that layer is not present in user_data.layers (found:
  [])".
- A `project.root` that does not exist is now an error that names it, and
  a `domain_from` layer that is missing names the file it looked for.

## 1.4.1

**Correctness**

- An area of interest derived from a layer (`input.user_data.domain_from`,
  e.g. landcover) no longer keeps that layer's holes. The outline is now
  the layer with interior holes filled and gaps narrower than one child
  grid cell bridged. Inside a hole the raw data used to win: with a
  landcover that leaves building footprints out, raw roofs survived next
  to the user's own, and a user buildings.tif was ignored exactly under
  the buildings (a re-measured 33 m building came out at its raw 9 m).
  An explicit `domain.shp` is used as drawn. The fix applies the next
  time the domains are computed (`--force`, a config change, or
  `project.overwrite`).

## 1.4.0

**Correctness**

- Run files no longer go stale silently. Each set records the domain
  geometry, topology and `nz` it was written for
  (`palm_preproc_templates_<case>.json`; older sets are read back from
  their own `_p3d` and pgem files). When the geometry changed - a
  different buffer, grid or area of interest - the existing files are
  moved to `_superseded/<time>/` and the set is regenerated, with a
  warning. They used to be kept with an info line, leaving `_p3d` files
  with the old `nx`/`ny` and child offset next to data for the new
  domains. A pgem file still in the pre-1.3.1 `nx`/`ny` convention is
  replaced the same way. Files missing from an otherwise current set are
  written with the kept files' topology and `nz` instead of a new choice
  (the submit script's `-X` could stop matching the `_p3d`), and the
  report shows the real core counts when all files were kept.
- `null` in the new layout overrides the site defaults where it means
  something: `input.user_data.domain: null` now selects `domain_from`
  (config/example_minimal.yaml and config/palmovka.yaml stopped with
  "Domain shapefile not found"), and `run.*`, `cluster.*` (including
  entries of `nodes` / `cores`), `domains.<d>.nz`, the npex/npey pins,
  `templates.case`, `report.file` and `advanced.templates_dir` can be
  cleared. Elsewhere `null` still means "use the default".
- `project.defaults: false` and `project.defaults: <path>` are honoured;
  the site defaults were looked up before the new layout was translated,
  so both were ignored. A relative path is looked up next to the config,
  then in the palm_preproc folder; a missing file is an error.
- The child rectangle always covers the area of interest. Centring first
  and then flooring the origin onto the parent grid left up to one parent
  cell of the area outside the child on the east/north side, in about
  three of four cases. Existing projects keep their saved geometry until
  rerun with `--force`.
- Child `nz` is at least `nz_tallest_factor` (default 1.5) x the tallest
  absolute rooftop, as well as `nz_factor` x the mean one, so a single
  tower among low blocks cannot reach the model top. New setting
  `advanced.grid.nz_tallest_factor` (`templates.values.
  child_nz_tallest_factor` in the pre-1.3 layout); the log says which
  rule set `nz`.
- Pinning only some of npex/npey restricts the topology chooser to
  layouts that agree with the pins; they used to be overwritten
  silently. A pin that does not divide the domain's grid points is an
  error, one outside the recommended rules a warning.
- `advanced.merge.masks.buildings` bounds the buildings-raster merge; it
  was accepted and ignored. Masks for `dem` are rejected, and a mask for
  a layer without user data is reported.
- Boundary cleanup removes line and point walls of the removed buildings
  (a wall drawn on a roof outline never matched); walls on an edge shared
  with a kept building stay.
- Grid spacings and offsets keep all their digits in the `_p3d`,
  pmeteo and the report's `&nesting_parameters` (dx = 0.25 was written
  as 0.2); placeholders are no longer counted twice; "nothing to merge."
  is no longer renamed to "advanced.merge."; the dry run shows the area
  of interest source when it comes from a layer; the "no topology" hint
  names real settings.

## 1.3.1

**Correctness**

- `pgem_<case>*.yaml` now get the number of grid points as `nx`/`ny`
  (the `_p3d` `nx`/`ny` + 1). They used to get the `_p3d` values, which
  are the last grid index; PALM-GeM reads `nx`/`ny` as point counts, so
  every static driver came out one column and one row short and PALM
  aborted in topography setup with PAC0333 ("static driver: horizontal
  dimension in x-direction (= 766) does not match the respective model
  dimension (= 767)"). The `_p3d` files, the processor topology and the
  clipped data were already right and are unchanged. Existing
  `pgem_*.yaml` files are kept on rerun (`templates.overwrite: false`):
  delete them, or add 1 to their `nx`/`ny` by hand, and rebuild the
  static drivers.

## 1.3.0

**Config layout, shared with palm2gis and palm_postproc**

- The two data sections move under `input:` (`input.raw_data`,
  `input.user_data`, `input.crs`, `input.domain_crs`,
  `input.aux_files`), so a config opens with where the data is.
- `templates.values` is split into what it actually held: `run:`
  (origin_time, length, wrf_date), `cluster:` (user, queue, walltime,
  node_cpus, `nodes: [min, max]`, `cores: [parent, child]`, the palmrun
  flags) and `advanced.cpu_topology` (the npex/npey pins and the chooser
  settings).
- `nz` moves to the domain it belongs to: `domains.child.nz` and
  `domains.parent.nz`, counted from the domain base.
- `clip`, `merge`, `boundary_cleanup`, `stages`, `templates.dir`, the
  grid constraints (`min_power`, `align_child_to_parent`,
  `strict_nesting`) and the topology settings move under `advanced`.
  `optimize_topology` per domain becomes
  `advanced.cpu_topology.optimize_child` / `optimize_parent`.
- `project.defaults` replaces `defaults_file` / `no_defaults`: a path, or
  `false` for none.
- An unknown or misspelt key in the new layout stops the run with a
  suggestion instead of being silently ignored. Log messages use the new
  names.
- Configs in the pre-1.3 layout still load unchanged, and either layout
  may be used in `defaults/default.yaml`.

## 1.2.1

**Logging - same style as palm2gis and palm_postproc**

- Every detail line carries a `[stage]` tag: `[config]`, `[state]`,
  `[domains]`, `[aux]`, `[clip]`, `[mask]`, `[merge]`, `[boundary]`,
  `[topology]`, `[templates]`, `[report]` (was a mix of `Config:`,
  `State:`, `child:`, `seasonal:`, `topology:` and untagged lines).
- Written outputs are logged at info (`[clip] wrote child/roofs.shp:
  4/4 features`, `[templates] wrote test_p3d`); outputs from an earlier
  run as `kept (exists)` / `kept (already done)`.
- Long messages shortened (topology auto-selection, nz auto-calculation,
  seasonal placeholders, cyclic templates, reassign_id); the details moved
  to code comments or debug.
- The dry-run plan uses palm2gis's layout: one line per stage, one
  `<action>: <path>` line per output, paths relative to output_dir.
- `output dir:` is logged at info; the final line reports the run time.

## 1.2.0

**Logging**

- The startup header is no longer printed twice. Attaching the default log
  file clears the handlers, so the header was re-emitted to reach the file
  - and appeared twice on the terminal. It now goes to the file handler
  alone via `emit_to_file_only()`.

**Correctness**

- `templates.values.length` accepts a bare number written as a STRING
  (`length: "29"`, which is also what a plain `29` becomes once quoted).
  It previously fell through the unit regex and returned None, so the
  simulation length was silently dropped and `<time>` /
  `<time_in_seconds>` were left as placeholders in the generated p3d.

- `_sub_keyed` anchors the key on its left, so a short key can no longer
  match the TAIL of a longer one. Without the anchor, substituting `nz`
  also fired inside `max_nz = <>` and `dz` inside `ref_dz = <>`, writing
  the wrong value into a namelist with no error anywhere. The shipped
  skeletons happen to contain no such pair, but adding one would have
  corrupted a run silently.

- The `domains` stage now really does reuse the geometry recorded in the
  resume state. The branch that did so was guarded by
  `state.is_done("domains") and ...`, which is unreachable — the function
  returns early on `is_done("domains")` a few lines above. In practice
  `--stages domains` and `--stages domains clip` fell through, recomputed
  the rectangles and re-prompted for the child size instead of reusing the
  decision already made. Keying on the saved specs alone makes the
  documented behaviour real; `--force` still recomputes.

- `boundary`: a landcover parcel claimed by several removed buildings now
  keeps the label from the FIRST building that claims it, which is what the
  docstring has always said. The previous code reassigned the parcel on
  every later hit, so the last building actually won.

**Performance**

- `boundary`: the per-building landcover lookups go through the layer's
  spatial index. Each removed building used to be tested against the whole
  landcover frame (two full `.intersection().area` passes), making the
  stage O(n_removed x n_landcover) — minutes on a domain with a few hundred
  boundary buildings and a city-wide landcover layer. The arithmetic is
  unchanged; only the candidate set is narrowed. The ring intersection is
  also computed once instead of twice.

- `merge`: the `difference` mode only differences the raw features the user
  geometry can actually touch, and `footprint` mode drops them by index
  query. Differencing every raw feature against one large unioned geometry
  was the most expensive operation in the pipeline on a city-wide layer.
  Verified to produce identical output to the previous implementation.

**Features**

- `--log-file PATH` appends the full log to a file, uncoloured and always
  dated. It defaults to `<output_dir>/palm_preproc.log`, so every case
  directory now keeps a record of how it was built — including the
  topology and child-sizing decisions, which are otherwise only visible on
  the terminal that ran it. `--log-file ''` opts out.

- `--version` prints the version and exits.

- `domains_report.txt` carries a provenance header: palm_preproc version,
  config file path, config hash (the same one the resume state uses, so two
  runs differing only in a setting are distinguishable) and the command
  line.

- `tests/`: pytest unit tests for the pure functions — the topology rules
  (`npe`, `valid_pairs`, `best_palm_grid`), grid snapping, the nesting
  validation including the strict-nesting guarantee holding by
  construction over several origins, the namelist substitution, the
  duration parser and the p3d -> p3dr swap. 48 tests, no data needed:

      pytest tests/

  `test.py` remains the end-to-end environment check; these are
  complementary — one proves the environment works, the other proves the
  arithmetic is right.

## 1.1.0

**Correctness**

- `project.state_file` accepts `false` (no state file, no resume) as well as
  `null` (default path) or an explicit path. A boolean previously crashed with
  `TypeError: argument should be a str ... not 'bool'` — which unquoted YAML
  values like `no` or `off` also produce.

- `merge.reassign_id` now **creates** the id column when the source layer does
  not have one, instead of silently doing nothing. A landcover layer without
  `lid` previously produced output without `lid`, which PALM-GeM reports as
  `column "lid" does not exist`. A layer that skips the merge step entirely
  (no user data for it) is now flagged with a warning naming the missing
  column.

- `boundary`: walls are now matched to boundary-truncated roofs by **geometry**
  (a wall lying under a removed roof's footprint) instead of by a shared
  building-id column. Id matching could delete walls of interior buildings
  whose id collided numerically with a removed roof's id.
- `boundary`: landcover under removed buildings is relabeled **per building** —
  local overlap threshold and a local majority vote from a ring around that
  building. Previously all removed roofs were dissolved into one footprint,
  which suppressed most relabels and assigned one global majority class to
  every parcel.
- `templates`: child `nz` is derived from the **mean absolute rooftop height**
  (terrain + building, referenced to the domain's lowest terrain point — the
  static driver's datum) rather than the relative building height, which
  under-sized `nz` on sloping terrain.
- `templates`: `origin_time` is written **unquoted** in pmeteo configs;
  palm_meteo parses it as a YAML timestamp and rejected the quoted form.
- `templates`: the "values not set" warning no longer reports `nz` as missing
  when it was successfully auto-calculated.

**Features**

- A `palmrun` submit script (`submit_<case>.sh`) is generated alongside the
  namelists, with `-X` (total MPI processes across parent and children) and
  `-T` taken from the topology chosen for the case, so the submit script can
  never disagree with the `npex`/`npey` in the `_p3d` files. Wall-clock limit,
  queue, palmrun config and activation string come from `templates.values`;
  disable with `templates.submit: false`.

- The pgem PostgreSQL password is read from the `PALM_PGEM_PASSWORD` environment variable instead of being stored in the templates; if unset, the `<pg_password>` placeholder is left for manual filling.

- Vector inputs may be any format GeoPandas reads (Shapefile, GeoPackage, GeoJSON, ...); the clipped vector outputs are always written as Shapefiles for PALM-GeM, converted after clipping.

- Seasonal, month-dependent temperatures in `defaults/templates/seasonal.yaml`,
  selected by the month of `origin_time`: water body temperatures per landcover
  type (`water_pars_temp`), soil temperature/moisture, and arbitrary scalar p3d
  parameters. Values are in Kelvin and substituted verbatim.
- Cyclic-boundary p3d templates (`template_cyclic_*`), enabled with
  `templates.cyclic: true`. These are a starting skeleton and log a TODO
  warning when used.
- `templates.values.hpc_user` and `wrf_dir` fill `<hpc_user>` / `<wrf_dir>` in
  the pgem and pmeteo templates, so each user sets their cluster identity once
  instead of editing templates.
- `templates.values.length` accepts a duration string with a unit
  (`"29 h"`, `"1 d"`) as well as a bare number of hours.
- `test.py`: builds a synthetic dataset in a temporary directory, runs the
  full pipeline and checks the outputs. Run it to verify a new environment.
  It defines its CRS explicitly rather than by EPSG code, so it does not
  depend on a healthy PROJ database, and reports a broken one as a warning
  about `crs.domain_output` rather than failing.

**Usability**

- Version and, in batch jobs, a "prompts auto-accept the recommended option"
  notice are logged at startup.
- Auto-selected processor topology and auto-accepted child sizing are now
  logged at INFO with what was chosen and what the alternatives were.
- Seasonal keys renamed to canonical PALM/PALM-GeM names
  (`water_pars_temp`, `soil_temperature`, `deep_soil_temperature`,
  `p3d_parameters`); the previous `*_k` names still work with a deprecation
  warning.
- README rewritten: table of contents, data-directory tree, per-stage sections.

## 1.0.0

Initial pipeline: `domains → clip → merge → boundary → templates → report`,
resumable state, topology-aware domain sizing, layered configuration.
