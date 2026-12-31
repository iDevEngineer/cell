from pathlib import Path
import struct
root=Path(__file__).resolve().parents[1]/"dist"
icons=root/"Cell.iconset"
chunks=[]
for typ, name in [(b"icp4","icon_16x16.png"),(b"icp5","icon_32x32.png"),(b"ic07","icon_128x128.png"),(b"ic08","icon_256x256.png"),(b"ic09","icon_512x512.png"),(b"ic10","icon_512x512@2x.png")]:
    data=(icons/name).read_bytes()
    chunks.append(typ+struct.pack(">I",len(data)+8)+data)
body=b"".join(chunks)
(root/"Cell.app/Contents/Resources/Cell.icns").write_bytes(b"icns"+struct.pack(">I",len(body)+8)+body)
