"""Read-only point-in-time scan of locally built Iceberg data."""
from pathlib import Path
import argparse, json
from pyiceberg.catalog.sql import SqlCatalog
from build import energy_summary, canon_population
ROOT=Path(__file__).resolve().parent
def query(dataset,snapshot_id,runtime):
    run=runtime/(runtime/"latest.txt").read_text().strip()
    catalog=SqlCatalog("timemachine",uri="sqlite:///"+(run/"catalog.db").as_posix(),warehouse=(run/"warehouse").as_posix(),init_catalog_tables="false",**{"py-io-impl":"pyiceberg.io.fsspec.FsspecFileIO"})
    t=catalog.load_table("history."+dataset)
    s=t.snapshot_by_id(snapshot_id) if snapshot_id is not None else t.current_snapshot()
    if s is None:raise ValueError("Snapshot not found")
    ar=t.scan(snapshot_id=s.snapshot_id).to_arrow()
    if dataset=="electricity":out=energy_summary(ar)
    else:
        rows=ar.to_pylist();out={"rows":len(rows),"total":sum(r["population"] for r in rows),"regions":canon_population(rows)}
    return {"snapshot_id":str(s.snapshot_id),"metrics":out}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("dataset",choices=["population","electricity"]);p.add_argument("--snapshot-id",type=int);p.add_argument("--runtime",type=Path,default=ROOT/"runtime")
    a=p.parse_args();print(json.dumps(query(a.dataset,a.snapshot_id,a.runtime),ensure_ascii=False,indent=2))
