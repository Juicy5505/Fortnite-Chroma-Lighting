"""Synthetic geometry checks, not a claim of live HUD calibration."""
import sys
from pathlib import Path
import unittest
import numpy as np
from PIL import Image,ImageDraw
import cv2
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
from build_vision import edit_grid, resource_counts


def fixture(n,cells):
    image=Image.new('RGB',(1920,1080),(15,30,10))
    draw=ImageDraw.Draw(image)
    x,y,size=500,200,600
    for i,value in enumerate(cells):
        r,c=divmod(i,n)
        fill=(35,120,220) if value is True else (100,100,100) if value is False else (180,20,20)
        draw.rectangle((x+c*size//n,y+r*size//n,x+(c+1)*size//n,y+(r+1)*size//n),fill=fill)
    for k in range(n+1):
        at=k*size//n
        draw.line((x+at,y,x+at,y+size),fill='white',width=6)
        draw.line((x,y+at,x+size,y+at),fill='white',width=6)
    return image


class BuildVisionTests(unittest.TestCase):
    def test_wall_and_floor_masks(self):
        for n,cells in ((2,(True,False,True,True)),(3,(True,False,True,True,False,True,False,True,True))):
            side,seen,score=edit_grid(fixture(n,cells),True)
            self.assertEqual((side,seen),(n,cells))
            self.assertGreaterEqual(score,.7)

    def test_perspective_grid(self):
        cells=(True,False,True,True)
        source=np.asarray(fixture(2,cells))
        matrix=cv2.getPerspectiveTransform(np.float32([[500,200],[1100,200],[1100,800],[500,800]]),
                                          np.float32([[420,180],[1250,230],[1200,830],[500,760]]))
        image=Image.fromarray(cv2.warpPerspective(source,matrix,(1920,1080)))
        self.assertEqual(edit_grid(image,True)[:2],(2,cells))

    def test_unsupported_cell_color_stays_unknown(self):
        cells=(True,None,True,False)
        self.assertEqual(edit_grid(fixture(2,cells),True)[:2],(2,cells))

    def test_no_context_no_grid_and_random_rectangle_rejected(self):
        self.assertEqual(edit_grid(fixture(2,(True,)*4),False),(0,(),0.))
        image=Image.new('RGB',(1920,1080),(30,100,190))
        ImageDraw.Draw(image).rectangle((400,200,1100,800),outline='white',width=6)
        self.assertEqual(edit_grid(image,True),(0,(),0.))
        self.assertEqual(edit_grid(Image.new('RGB',(1920,1080),'black'),True),(0,(),0.))

    def test_resource_row_layout_and_ambiguity(self):
        row=[('999',.86,.78),('125',.90,.78),('40',.94+.001,.78)]
        self.assertEqual(resource_counts(row,(1920,1080)),(999,125,40))
        self.assertEqual(resource_counts(row+[('9',.98,.78)],(1920,1080)),())
        self.assertEqual(resource_counts([('50',.3,.5),('60',.5,.5),('70',.7,.5)],(1920,1080)),())
        self.assertEqual(resource_counts(row+[('90',.86,.83),('80',.90,.83),('70',.941,.83)],(1920,1080)),())

if __name__=='__main__':
    unittest.main()
