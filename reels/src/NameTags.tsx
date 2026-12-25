import React from 'react';
import {AbsoluteFill, Easing, interpolate} from 'remotion';
import {CAPTION_FONT} from './brand';
import {HEIGHT, NameTag, WIDTH} from './schema';

const EDGE = 40; // keep tags this far from the sides
const LOWEST_ROW = 985; // just above the back rim of the plate and of the bowl, so tags never cover the pile

type Slot = {x: number; y: number; width: number};

const GAP = 16;
const MAX_ROWS = 3; // more would climb into the sign-off text

const widthOf = (name: string, size: number) => name.length * size * 0.62 + size * 1.1;

/**
 * Parks the tags above the plate in as few rows as fit, each as close as possible to its penne.
 * Neighbours go to alternating rows; text only shrinks when the names wouldn't fit otherwise.
 */
export const parkTags = (tags: NameTag[]): {size: number; slots: Slot[]} => {
  const order = tags.map((_, i) => i).sort((a, b) => lastPoint(tags[a])[0] - lastPoint(tags[b])[0]);
  const room = WIDTH - 2 * EDGE;
  const split = (count: number) =>
    Array.from({length: count}, (_, r) => order.filter((_unused, k) => k % count === r));

  let size = 48;
  let rows = split(1);
  search: for (size of [48, 40, 34, 28, 24]) {
    for (let count = 1; count <= MAX_ROWS; count++) {
      rows = split(count);
      const fits = rows.every(
        (row) => row.reduce((sum, i) => sum + widthOf(tags[i].name, size) + GAP, -GAP) <= room,
      );
      if (fits) break search;
    }
  }

  const slots: Slot[] = [];
  rows.forEach((row, r) => {
    let left = EDGE; // left edge of the free space
    for (const i of row) {
      const width = widthOf(tags[i].name, size);
      const x = Math.max(left + width / 2, lastPoint(tags[i])[0] * WIDTH);
      slots[i] = {x, y: LOWEST_ROW - r * size * 1.95, width};
      left = x + width / 2 + GAP;
    }
    let right = WIDTH - EDGE; // push back anything that ran off the right side
    for (const i of [...row].reverse()) {
      slots[i].x = Math.min(slots[i].x, right - slots[i].width / 2);
      right = slots[i].x - slots[i].width / 2 - GAP;
    }
  });
  return {size, slots};
};

const lastPoint = (tag: NameTag) => tag.path[tag.path.length - 1];

/** The last frame where the penne was still dropping fast. */
const landingOf = (tag: NameTag) => {
  for (let i = tag.path.length - 1; i > 0; i--) {
    if (tag.path[i][1] - tag.path[i - 1][1] > 0.02) return i;
  }
  return 0;
};

/** Names that fall with their penne, then park above the plate with a line down to it. */
export const NameTags: React.FC<{tags: NameTag[]; index: number}> = ({tags, index}) => {
  const {size, slots} = parkTags(tags);
  const drawn = tags.map((tag, i) => {
    const at = Math.min(index, tag.path.length - 1);
    const penne = {x: tag.path[at][0] * WIDTH, y: tag.path[at][1] * HEIGHT};
    const landing = landingOf(tag);
    const parked = interpolate(at, [landing, landing + 16], [0, 1], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
      easing: Easing.bezier(0.3, 0, 0.2, 1),
    });
    const half = slots[i].width / 2;
    const flyingX = Math.min(WIDTH - EDGE - half, Math.max(EDGE + half, penne.x));
    return {
      name: tag.name,
      penne,
      visible: penne.y > 0,
      x: flyingX + (slots[i].x - flyingX) * parked,
      y: penne.y - 90 + (slots[i].y - (penne.y - 90)) * parked,
    };
  });

  return (
    <AbsoluteFill>
      <svg width={WIDTH} height={HEIGHT} style={{position: 'absolute', inset: 0}}>
        {drawn.map((d, i) =>
          d.visible ? (
            <g key={i}>
              <line x1={d.x} y1={d.y} x2={d.penne.x} y2={d.penne.y} stroke="#FFFFFF" strokeWidth={4} />
              <circle cx={d.penne.x} cy={d.penne.y} r={9} fill="#FFFFFF" />
            </g>
          ) : null,
        )}
      </svg>
      {drawn.map((d, i) =>
        d.visible ? (
          <div
            key={i}
            style={{
              position: 'absolute',
              left: d.x,
              top: d.y,
              translate: '-50% -50%',
              background: '#FFFFFF',
              color: '#8E1B12',
              fontFamily: CAPTION_FONT,
              fontWeight: 800,
              fontSize: size,
              lineHeight: 1,
              padding: `${size * 0.3}px ${size * 0.5}px`,
              borderRadius: size,
              whiteSpace: 'nowrap',
            }}
          >
            {d.name}
          </div>
        ) : null,
      )}
    </AbsoluteFill>
  );
};
