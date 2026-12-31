"""Generate original geometric plates and a self-contained example plan."""
import json
from pathlib import Path
import sys
import numpy as np
import cv2 as cv

folder = Path(sys.argv[1] if len(sys.argv)>1 else "demo")
folder.mkdir(parents=True, exist_ok=False)
w,h = 960,540
y,x = np.mgrid[:h,:w]
p = np.array([[245,339],[402,174],[481,260],[546,194],[714,339],[245,339]])
q = np.linspace(0,2*np.pi,401)-np.pi/2
ring = np.rint(np.c_[480+246*np.cos(q),270+246*np.sin(q)]).astype(int)
shots, strokes = [], []
for i in range(3):
    light = np.exp(-((x-620+i*140)**2+(y-190)**2)/115000)
    a = np.uint8(np.array([24,14,7])+light[:,:,None]*[80,53,24])
    if i < 2:
        cv.fillPoly(a,[np.vstack([p[:-1],[960,450],[960,540],[0,540],[0,406]])],
                    [(65,81,137),(77,60,37)][i],cv.LINE_AA)
        cv.fillPoly(a,[np.int32([p[1],[330,540],[590,540],p[2]])],(45,38,30),cv.LINE_AA)
        cv.line(a,tuple(p[0]),tuple(p[4]),(97,108,134),2,cv.LINE_AA)
    else:
        cv.circle(a,(480,270),246,(43,31,18),-1,cv.LINE_AA)
        cv.circle(a,(480,270),242,(90,68,42),5,cv.LINE_AA)
    name = f"plate{i}.png"
    cv.imencode(".png",a)[1].tofile(folder/name)
    shots.append(dict(image=name,end=[1.5,3,6][i]))
    pts = [p[:4],p[3:],ring][i]
    strokes.append(dict(time=[[.18,1.5],[1.5,3],[3,5.45]][i],points=pts.tolist()))
cfg = dict(size=[w,h],fps=30,fade=.15,width=2,shots=shots,strokes=strokes)
(folder/"plan.json").write_text(json.dumps(cfg,ensure_ascii=False),encoding="utf8")

