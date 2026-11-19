"""Render the five match-calibrated 0.2.27 cues directly from the controller."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from storyboard import CUES, css, frames_for

OUTPUT = Path(__file__).resolve().parents[1] / 'workshop' / 'hud-cues.gif'
LABELS = {
    'Reboot card beacon': 'Waiting for a reboot',
    'Emote wheel': 'Emote selection',
    'Reload (epic)': 'Epic magazine refill',
    'Shield impact meter': 'Shield   50 to 20',
    'Health impact meter': 'Health   100 to 97',
}
FRAME_MS = 50
TIMES = [i * FRAME_MS / 1000 for i in range(60)]


def main():
    builders = {title: build for title, _, _, build in CUES}
    tracks = {label: frames_for(builders[title], TIMES) for title, label in LABELS.items()}
    title_font = ImageFont.load_default(size=23)
    font = ImageFont.load_default(size=16)
    frames = []
    for index, at in enumerate(TIMES):
        image = Image.new('RGB', (570, 565), '#10151d')
        draw = ImageDraw.Draw(image)
        draw.text((20, 15), 'Fortnite Chroma  •  Match cues', font=title_font, fill='#f2f4f8')
        draw.text((20, 49), 'Huntsman underglow   /   Bottom row is the wrist rest',
                  font=font, fill='#b4c1d0')
        draw.text((490, 20), f'{at:.2f} s', font=font, fill='#b4c1d0')
        for row, (label, track) in enumerate(tracks.items()):
            top = 87 + row * 96
            draw.text((20, top + 31), label, font=font, fill='#f2f4f8')
            cells = track[index][1]['underglow']
            for r in range(8):
                for c in range(24):
                    x, y = 212 + c * 14, top + r * 9 + (3 if r == 7 else 0)
                    fill = css(cells.get((r, c), (0, 0, 0)))
                    draw.rectangle((x, y, x + 12, y + 7), fill=fill)
        frames.append(image)
    frames[0].save(OUTPUT, save_all=True, append_images=frames[1:], loop=0, duration=FRAME_MS)
    print(OUTPUT)


if __name__ == '__main__':
    main()
