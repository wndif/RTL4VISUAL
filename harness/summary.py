import csv, glob, statistics as st
from collections import Counter

rows = []
for f in glob.glob("manifest/*_sig.csv"):
    rows += list(csv.DictReader(open(f)))
print("total sig rows", len(rows))
print("by arch", dict(Counter(r["archetype"] for r in rows)))
obs = {}
for f in glob.glob("manifest/*_obs.csv"):
    for r in csv.DictReader(open(f)):
        obs[r["id"]] = int(r["observable"])
print("observable", sum(obs.values()), "of", len(obs))
ps = [float(r["psnr"]) for r in rows if r["psnr"]]
print("psnr median %.2f min %.2f max %.2f" % (st.median(ps), min(ps), max(ps)))
low = sum(1 for p in ps if p < 15)
print("below 15 dB", low, "of", len(ps))
