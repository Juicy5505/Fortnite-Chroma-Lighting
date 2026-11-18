"""Conservative, RAM-only build HUD readers. Unknown/occluded cells stay unknown.

A detected edit grid requires the visible CONFIRM + RESET context, a convex
panel, and both internal grid axes. No mouse-position or game-memory inference.
"""
import re
import numpy as np


def edit_context(text):
    words = set(re.findall(r'[a-z]+', text.lower()))
    return {'confirm', 'reset'} <= words


def resource_counts(words, size):
    """Unique row of three resource counts, left-to-right wood/brick/metal.

    Layout gate is deliberately narrow: bottom-right HUD, regular spacing.
    Different HUD scales/layouts return unknown pending calibration.
    """
    w, h = size
    numbers = [(int(t), x, y) for t, x, y in words
               if re.fullmatch(r'\d{1,3}', t) and .78 < x < .995 and .68 < y < .88]
    rows = set()
    for _, _, y in numbers:
        row = sorted((v, x, yy) for v, x, yy in numbers if abs(yy-y)*h < 9)
        row.sort(key=lambda p:p[1])
        if len(row) != 3:
            continue
        gaps = [(row[i+1][1]-row[i][1])*w/h for i in range(2)]
        if min(gaps) >= .035 and max(gaps) <= .085 and abs(gaps[0]-gaps[1]) < .015 and row[-1][1] > .94:
            rows.add(tuple(p[0] for p in row))
    return next(iter(rows)) if len(rows) == 1 else ()


def edit_grid(image, enabled=False):
    """Return (side, top-to-bottom retained cells, confidence), or unknown.

    Blue cells are retained; neutral gray cells are removed. This polarity and
    the thresholds need live calibration on the user's edit view. Samples with
    terrain, player occlusion, red cells or unsupported colors return None.
    """
    if not enabled:
        return 0, (), 0.
    try:
        import cv2
    except ImportError:
        return 0, (), 0.
    w, h = image.size
    crop = image.crop((int(w*.12), int(h*.10), int(w*.90), int(h*.85))).convert('RGB')
    scale = min(1., 960/crop.width)
    if scale < 1:
        crop = crop.resize((round(crop.width*scale), round(crop.height*scale)))
    rgb = np.asarray(crop)
    light = ((rgb.min(2) > 155) & (rgb.max(2).astype(int)-rgb.min(2) < 75)).astype('uint8')*255
    contours, _ = cv2.findContours(light, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    results = []
    area = crop.width*crop.height
    for contour in sorted(contours, key=cv2.contourArea, reverse=True)[:80]:
        if not .04*area < cv2.contourArea(contour) < .92*area:
            continue
        quad = cv2.approxPolyDP(contour, .025*cv2.arcLength(contour, True), True)
        if len(quad) != 4 or not cv2.isContourConvex(quad):
            continue
        pts = quad[:, 0, :].astype('float32')
        # Order clockwise starting at the top-left. Reject extreme foreshortening.
        center = pts.mean(0)
        pts = pts[np.argsort(np.arctan2(pts[:,1]-center[1], pts[:,0]-center[0]))]
        pts = np.roll(pts, -int(np.argmin(pts.sum(1))), axis=0)
        lengths = np.linalg.norm(pts-np.roll(pts, 1, axis=0), axis=1)
        if lengths.min() < 45 or lengths.max()/lengths.min() > 5:
            continue
        target = np.float32([[0,0],[239,0],[239,239],[0,239]])
        matrix = cv2.getPerspectiveTransform(pts, target)
        panel = cv2.warpPerspective(rgb, matrix, (240,240))
        white = (panel.min(2) > 155) & (panel.max(2).astype(int)-panel.min(2) < 75)
        for n in (2,3):
            coverage = []
            for k in range(1,n):
                at = round(239*k/n)
                coverage.extend((white[at-4:at+5,8:-8].any(0).mean(),
                                 white[8:-8,at-4:at+5].any(1).mean()))
            if min(coverage) < .70:
                continue
            cells = []
            certainty = []
            for row in range(n):
                for col in range(n):
                    a,b = round(row*240/n+240/n*.20), round((row+1)*240/n-240/n*.20)
                    c,d = round(col*240/n+240/n*.20), round((col+1)*240/n-240/n*.20)
                    patch = panel[a:b,c:d].astype(float)
                    r,g,b = patch[:,:,0],patch[:,:,1],patch[:,:,2]
                    blue = ((b > 100)&(b > r*1.20)&(g > r*1.12)&(b > g*1.06)).mean()
                    neutral = ((patch.max(2)-patch.min(2) < 42)&(patch.mean(2) > 35)&(patch.mean(2) < 220)).mean()
                    cells.append(True if blue > .65 else False if neutral > .75 and blue < .12 else None)
                    certainty.append(max(blue,neutral))
            if sum(v is not None for v in cells) < n*n*.65 or True not in cells:
                continue
            results.append((n, tuple(cells), float(min(coverage))))
    # Nested contours of the same panel are fine. Conflicting candidates are not.
    unique = {(n,cells) for n,cells,_ in results}
    if len(unique) != 1:
        return 0, (), 0.
    n,cells = next(iter(unique))
    return n,cells,round(max(score for nn,cc,score in results if (nn,cc)==(n,cells)),3)
