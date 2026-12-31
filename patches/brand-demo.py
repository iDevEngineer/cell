from pathlib import Path
root=Path(__file__).resolve().parents[1]/".toolchain/blood-0.0.28"
for name in ("transport.blood", "transport_tests.blood"):
    p=root/"pkg/ui/terminal"/name
    p.write_text(p.read_text().replace("Blood Terminal Demo", "Cell Demo").replace("https://opencode.ai", "https://blood-lang.org").replace("4mOpenCode", "4mBlood language"))
