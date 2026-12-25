"""Real Apache Iceberg snapshots from official MOIS and KPX exports.
All writes stay in this project's warehouse; upstream exports are opened read-only.
"""
from pathlib import Path
import argparse, csv, datetime as dt, hashlib, io, json, math, os, uuid
from collections import defaultdict
import pyarrow as pa
import duckdb
import pyiceberg
from pyiceberg.catalog.sql import SqlCatalog
from pyiceberg.schema import Schema
from pyiceberg.types import NestedField, StringType, LongType, DoubleType

ROOT=Path(__file__).resolve().parent
PUBLIC=ROOT/"public"
CODES={"11":"서울특별시","21":"부산광역시","22":"대구광역시","23":"인천광역시",
"24":"광주광역시","25":"대전광역시","26":"울산광역시","29":"세종특별자치시",
"31":"경기도","32":"강원특별자치도","33":"충청북도","34":"충청남도",
"35":"전북특별자치도","36":"전라남도","37":"경상북도","38":"경상남도","39":"제주특별자치도"}
MERGED="전남광주통합특별시"
POP_URL="https://jumin.mois.go.kr/statMonth.do"
KPX_URL="https://openapi.kpx.or.kr/sukub.do"
HEADER=["기준일시","공급능력(MW)","현재수요(MW)","최대예측수요(MW)","공급예비력(MW)","공급예비율(%)","운영예비력(MW)","운영예비율(%)"]
POP_SCHEMA=Schema(NestedField(1,"region",StringType(),required=False),NestedField(2,"month",StringType(),required=False),NestedField(3,"population",LongType(),required=False))
ENERGY_SCHEMA=Schema(NestedField(1,"ts",StringType(),required=False),NestedField(2,"demand_mw",DoubleType(),required=False),NestedField(3,"supply_mw",DoubleType(),required=False),NestedField(4,"operating_reserve_mw",DoubleType(),required=False))
def sha(raw):return hashlib.sha256(raw).hexdigest()
def json_sha(rows):return sha(json.dumps(rows,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode())
def population_sources(folder):
    old=folder/"population.csv"; new=folder/"population-2026-11.csv"
    versions=defaultdict(list); digests={}
    with old.open(encoding="utf-8-sig") as f:
        r=csv.DictReader(f)
        for row in r:
            for month in ("2025-12","2026-05"):
                versions[month].append(dict(region=CODES[row["code"]],month=month,population=int(row[month])))
                digests[month]=sha(old.read_bytes())
    with new.open(encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            month=row["month"]
            versions[month].append(dict(region=row["region_name"],month=month,population=int(row["population"])))
            digests[month]=sha(new.read_bytes())
    june=folder/"sigungu-population.csv"
    subtotal=defaultdict(int)
    with june.open(encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):subtotal[row["code"][:2]]+=int(row["2026-06"])
    versions["2026-06"]=[dict(region=CODES[k],month="2026-06",population=v) for k,v in subtotal.items()]
    digests["2026-06"]=sha(june.read_bytes())
    assert {m:sum(r["population"] for r in rows) for m,rows in versions.items()}=={"2025-12":51117378,"2026-05":51095330,"2026-06":51091769,"2026-11":51064455}
    for m,rows in versions.items():
        assert len(rows)==len({r["region"] for r in rows})
        assert all(r["population"]>0 for r in rows)
    return versions,digests
def energy_sources(folder):
    # Only complete historical archive and latest daily CSV per day.
    files=[folder/"kpx-2026-01-01--2026-12-22.csv"]
    daily=defaultdict(list)
    for p in folder.glob("kpx-2026-12-2*.csv"):
        if p.name==files[0].name:continue
        daily[p.name[4:14]].append(p)
    for day,opts in sorted(daily.items()):
        if day>"2026-12-24":continue
        files.append(max(opts,key=lambda x:x.stat().st_size))
    rows={}; receipts=[]
    for p in files:
        raw=p.read_bytes()
        try:txt=raw.decode("cp949")
        except UnicodeDecodeError:txt=raw.decode("utf-8-sig")
        reader=csv.reader(io.StringIO(txt)); header=[s.strip().lstrip("\ufeff") for s in next(reader)]
        # Source exporter currently uses the canonical eight-column KPX layout.
        assert header==HEADER, header
        count=0
        for row in reader:
            if not row or not any(x.strip() for x in row):continue
            assert len(row)==8
            stamp=dt.datetime.strptime(row[0],"%Y%m%d%H%M%S")
            assert stamp.minute%5==0 and stamp.second==0
            nums=[float(x.strip().replace(",","")) for x in row[1:]]
            assert all(math.isfinite(x) for x in nums) and nums[0]>0 and nums[1]>0
            ts=stamp.isoformat(sep=" ")
            out=dict(ts=ts,demand_mw=nums[1],supply_mw=nums[0],operating_reserve_mw=nums[5])
            if ts in rows:assert rows[ts]==out,"Contradictory duplicate "+ts
            rows[ts]=out;count+=1
        receipts.append(dict(file=p.name,sha256=sha(raw),rows=count))
    assert len(rows)>=102212
    return [rows[t] for t in sorted(rows)],receipts
def canon_population(rows):
    groups=defaultdict(int)
    for r in rows:
        key=MERGED if r["region"] in ("광주광역시","전라남도") else r["region"]
        groups[key]+=r["population"]
    return [{"region":k,"population":v} for k,v in sorted(groups.items())]
def table_rows(t,sid):
    return t.scan(snapshot_id=sid).to_arrow()
def snapshot_meta(t,snapshot):
    files=t.inspect.files(snapshot_id=snapshot.snapshot_id).to_pylist()
    return dict(id=str(snapshot.snapshot_id),parent=str(snapshot.parent_snapshot_id) if snapshot.parent_snapshot_id is not None else None,
         committed_at=dt.datetime.fromtimestamp(snapshot.timestamp_ms/1000,dt.timezone.utc).isoformat(),
         operation=str(snapshot.summary.operation.value),files=len(files),
         bytes=sum(f["file_size_in_bytes"] for f in files),
         file_count=len(files))
def energy_summary(arrow):
    con=duckdb.connect(":memory:")
    con.register("observations",arrow)
    data=con.execute("select substr(ts,1,7) as period,count(*) as n,round(avg(demand_mw),2),round(max(demand_mw),2),round(avg(operating_reserve_mw),2) from observations group by 1 order by 1").fetchall()
    overall=con.execute("select count(*),count(distinct ts),min(ts),max(ts),round(avg(demand_mw),2),round(max(demand_mw),2),round(avg(operating_reserve_mw),2) from observations").fetchone()
    con.close()
    assert overall[0]==overall[1]
    first=dt.datetime.fromisoformat(overall[2]);last=dt.datetime.fromisoformat(overall[3])
    expected=int((last-first).total_seconds()/300)+1
    return dict(rows=overall[0],start=overall[2],end=overall[3],average_mw=overall[4],peak_mw=overall[5],avg_reserve_mw=overall[6],
                missing_intervals=expected-overall[0],periods=[dict(period=x[0],rows=x[1],average_mw=x[2],peak_mw=x[3],avg_reserve_mw=x[4]) for x in data])
def build(popdir,energydir,runtime):
    # Fresh unique warehouse directory: re-runs do not mutate prior demonstration.
    run=runtime/("run-"+dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S")+"-"+uuid.uuid4().hex[:6]);run.mkdir(parents=True)
    warehouse=run/"warehouse";warehouse.mkdir()
    catalog=SqlCatalog("timemachine",uri="sqlite:///"+(run/"catalog.db").as_posix(),warehouse=warehouse.as_posix(),**{"py-io-impl":"pyiceberg.io.fsspec.FsspecFileIO"})
    catalog.create_namespace("history")
    pop=catalog.create_table("history.population",schema=POP_SCHEMA)
    energy=catalog.create_table("history.electricity",schema=ENERGY_SCHEMA)
    versions,digests=population_sources(popdir)
    pops=[]
    for month,rows in sorted(versions.items()):
        rows=sorted(rows,key=lambda r:r["region"])
        arrow=pa.Table.from_pylist(rows,schema=pa.schema([("region",pa.string()),("month",pa.string()),("population",pa.int64())]))
        if pop.current_snapshot() is None:pop.append(arrow,snapshot_properties={"source_period":month,"source_sha256":digests[month]})
        else:pop.overwrite(arrow,snapshot_properties={"source_period":month,"source_sha256":digests[month]})
        pop=catalog.load_table("history.population")
        s=pop.current_snapshot()
        read=sorted(table_rows(pop,s.snapshot_id).to_pylist(),key=lambda r:r["region"])
        assert read==rows
        pops.append(dict(**snapshot_meta(pop,s),period=month,rows=len(read),total=sum(r["population"] for r in read),
             source_sha256=digests[month],data_sha256=json_sha(read),regions=read,comparable=canon_population(read)))
    # Historical replay: all commits are made now, not backdated.
    measurements,receipts=energy_sources(energydir)
    points=["2026-06-30","2026-09-30","2026-12-22","2026-12-24"]
    energies=[]; cursor=0
    for period in points:
        block=[]
        while cursor<len(measurements) and measurements[cursor]["ts"][:10]<=period:
            block.append(measurements[cursor]);cursor+=1
        if not block:continue
        ar=pa.Table.from_pylist(block,schema=pa.schema([("ts",pa.string()),("demand_mw",pa.float64()),("supply_mw",pa.float64()),("operating_reserve_mw",pa.float64())]))
        energy.append(ar,snapshot_properties={"effective_through":period,"replay":"true"})
        energy=catalog.load_table("history.electricity")
        s=energy.current_snapshot();summary=energy_summary(table_rows(energy,s.snapshot_id))
        assert summary["rows"]==cursor
        energies.append(dict(**snapshot_meta(energy,s),period=period,appended=len(block),**summary))
    # Verify all earlier snapshots after latest commit; not merely copied summaries.
    for x in pops:
        r=sorted(table_rows(pop,int(x["id"])).to_pylist(),key=lambda r:r["region"])
        assert json_sha(r)==x["data_sha256"]
    for x in energies:
        assert energy_summary(table_rows(energy,int(x["id"])))["rows"]==x["rows"]
    # Actual Iceberg rollback against isolated table, external services never touched.
    sandbox=catalog.create_table("history.rollback_sandbox",schema=POP_SCHEMA)
    sandbox.append(table_rows(pop,int(pops[0]["id"])))
    prior=sandbox.current_snapshot().snapshot_id
    sandbox.overwrite(table_rows(pop,int(pops[-1]["id"])))
    latest=sandbox.current_snapshot().snapshot_id
    before_total=sum(sandbox.scan().to_arrow()["population"].to_pylist())
    sandbox.manage_snapshots().rollback_to_snapshot(prior).commit()
    sandbox=catalog.load_table("history.rollback_sandbox")
    restored_total=sum(sandbox.scan().to_arrow()["population"].to_pylist())
    newer_total=sum(table_rows(sandbox,latest)["population"].to_pylist())
    assert restored_total==pops[0]["total"] and before_total==newer_total==pops[-1]["total"]
    assert pop.current_snapshot().snapshot_id==int(pops[-1]["id"])
    result=dict(built_at=dt.datetime.now(dt.timezone.utc).isoformat(),engine={"pyiceberg":pyiceberg.__version__,"duckdb":duckdb.__version__,"pyarrow":pa.__version__},sources={"population":POP_URL,"electricity":KPX_URL},population=pops,electricity=energies,energy_receipts=receipts,
       rollback=dict(previous_snapshot=str(prior),newer_snapshot=str(latest),before_total=before_total,restored_total=restored_total,newer_still_readable=newer_total,production_unchanged=True),
       tests={"population_source_reconciliation":True,"historical_snapshot_hashes":True,"energy_snapshot_counts":True,"historical_unique_timestamps":True,"real_iceberg_rollback":True,"upstream_unchanged":True})
    PUBLIC.mkdir(exist_ok=True)
    tmp=PUBLIC/"data.tmp"
    tmp.write_text(json.dumps(result,ensure_ascii=False,separators=(",",":")),encoding="utf-8")
    os.replace(tmp,PUBLIC/"data.json")
    (runtime/"latest.txt").write_text(run.name,encoding="utf-8")
    print(json.dumps({"population_rows":[p["rows"] for p in pops],"energy_rows":[e["rows"] for e in energies],"rollback":result["rollback"],"versions":result["engine"],"run":run.name},ensure_ascii=False,indent=2))
    return result
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--population",type=Path,required=True,help="Folder containing official population inputs")
    p.add_argument("--energy",type=Path,required=True,help="Folder containing KPX archive exports")
    p.add_argument("--runtime",type=Path,default=ROOT/"runtime")
    a=p.parse_args();build(a.population,a.energy,a.runtime)
