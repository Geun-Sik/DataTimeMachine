# Data Time Machine | Apache Iceberg historical snapshot lab

[Live dashboard](https://gsleelab.com/datatimemachine/)

A lightweight, genuinely executed lakehouse portfolio: local **Apache Iceberg via PyIceberg**, Parquet data files, Avro manifests, SQLite catalog, PyArrow scan and DuckDB analytical SQL. No Spark/JVM or continuously running service is claimed. The SQLite catalog is development-only; for team production use a remote catalog and object storage.

## Actual pipeline

```
Official MOIS population snapshots     Official KPX 5-minute CSV archive
             | source reconciliation     | dedupe + validate intervals
             v                           v
  Iceberg table population      Iceberg table electricity
       overwrite snapshots        incremental append snapshots
             |                           |
             +-- scan(snapshot_id) -------+
                         |
                   PyArrow / DuckDB
                         |
                static read-only JSON
                         |
               interactive time-machine UI
```

Historical replay: snapshot **coverage date** is the source data's date. Actual Iceberg commitment times are today's real execution times and are not backdated. The public page shows validated exported results; it does not run SQL on the public host or expose write access. Local CLI performs real snapshot reads. Every build uses an isolated unique warehouse and publishes the JSON atomically only after validation succeeds.

- Population: 2025-12 (51,117,378), 2026-05 (51,095,330), 2026-06 (51,091,769), 2026-11 (51,064,455). June uses 252 municipal rows grouped by provincial code. The 2026-07 administrative merger is modeled by preserving native 17/16-region records and computing a stable 16-region comparison: pre-merger Gwangju + Jeonnam vs the post-merger unified region. No invented regional values.
- Electricity: official KPX 5-minute nationwide measurements, chronological incremental append through June, September, December 22, December 24 (actual last available timestamp shown). Conflicts fail the build, exact duplicates deduplicated; gaps not imputed. Power is MW, not MWh.
- Rollback test: separate sandbox Iceberg table overwritten then rolled back using native snapshot management. Both the recovered older state and newer snapshot remain readable. Main population table and upstream services remain untouched.
- All IDs, data-file counts, timestamps, source SHA-256 and aggregates in public/data.json are derived from the actual build. Only public-source aggregates are included; runtime warehouse, raw data files and dependencies stay local. The browser rollback button previews version selection only.
- Source data is historical and not automatically refreshed; scheduled refresh, distributed compute and external object storage are future work.

## Run locally

Python 3.12 recommended. Prepare the original official-source CSV exports as described below.

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python build.py --population <population-folder> --energy <kpx-folder>
.venv\Scripts\python -m unittest -v test_snapshots
.venv\Scripts\python query.py population --snapshot-id <ID>
.venv\Scripts\python query.py electricity
.venv\Scripts\python -m http.server 8123 --directory public --bind 127.0.0.1
```

Open http://127.0.0.1:8123. Source inputs are never modified.

Population inputs: `population.csv` columns code,2025-12,2026-05 (SGIS provincial codes); `sigungu-population.csv` columns code,name,2026-06 (SGIS districts); `population-2026-11.csv` columns month,region_name,population. KPX inputs: official CSV `kpx-2026-01-01--2026-12-22.csv`, plus daily exports `kpx-2026-12-23--2026-12-23-*.csv` and `kpx-2026-12-24--2026-12-24-*.csv`. Prior projects retain original/source-supported exports; public repo includes build source and compact aggregate export, not large original files.

## Attribution / data sources

- [MOIS resident registration population monthly tables](https://jumin.mois.go.kr/statMonth.do); December 2025 and May 2026 [Chungcheongbuk-do official national statistics table](https://www.chungbuk.go.kr/www/contents.do?key=448); June summary crosschecked against [KOSIS indicator](https://kosis.kr/visual/nsportalStats/detailContents.do?listId=A&statJipyoId=3647&vStatJipyoId=4887).
- [MOIS 2026-07 administrative change](https://mois.go.kr/frt/bbs/type001/commonSelectBoardArticle.do?bbsId=BBSMSTR_000000000052&nttId=127039).
- [Korea Power Exchange 5-minute archive](https://openapi.kpx.or.kr/sukub.do), [official public-data metadata](https://www.data.go.kr/data/15099819/fileData.do).
- [PyIceberg API documentation](https://py.iceberg.apache.org/api/) and [catalog configuration](https://py.iceberg.apache.org/configuration/).

Snapshot history presents selected complete checkpoints. An Iceberg overwrite can emit intermediate delete and append snapshots; intermediate delete states are not shown as published historical checkpoints.
