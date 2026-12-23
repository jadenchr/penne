import {Audio, Video} from '@remotion/media';
import React from 'react';
import {
  AbsoluteFill,
  Easing,
  Img,
  Interactive,
  Sequence,
  interpolate,
  staticFile,
  useCurrentFrame,
} from 'remotion';
import {CAPTION_FONT, RED_GLOW} from './brand';
import {Footage} from './schema';

const FILL: React.CSSProperties = {
  position: 'absolute',
  inset: 0,
  width: '100%',
  height: '100%',
  objectFit: 'cover',
};

/** Big bold caption that pops in at `from` (frame within its scene). */
export const Caption: React.FC<{
  text: string;
  from: number;
  size: number;
  top: number;
  color: string;
  shadow: boolean;
}> = ({text, from, size, top, color, shadow}) => {
  const frame = useCurrentFrame();
  if (frame < from) return null;
  return (
    <Interactive.Div
      name="Caption"
      style={{
        position: 'absolute',
        left: 80,
        right: 80,
        top,
        textAlign: 'center',
        fontFamily: CAPTION_FONT,
        fontWeight: 800,
        fontSize: size,
        lineHeight: 1.02,
        letterSpacing: '-0.01em',
        whiteSpace: 'pre-line',
        color,
        textShadow: shadow ? '0 6px 30px rgba(70, 8, 4, 0.35)' : 'none',
        opacity: interpolate(frame, [from, from + 4], [0, 1], {
          extrapolateLeft: 'clamp',
          extrapolateRight: 'clamp',
        }),
        scale: interpolate(frame, [from, from + 12], [0.7, 1], {
          extrapolateLeft: 'clamp',
          extrapolateRight: 'clamp',
          easing: Easing.spring({damping: 12}),
          output: 'perceptual-scale',
        }),
      }}
    >
      {text}
    </Interactive.Div>
  );
};

// Our own synthesized sounds (tools/make_sfx.py); whoosh, click and ding come from @remotion/sfx.
export const SFX = {
  pop: staticFile('sfx/pop.wav'),
  tinks: [staticFile('sfx/tink.wav'), staticFile('sfx/tink-2.wav'), staticFile('sfx/tink-3.wav')],
  tinkSoft: staticFile('sfx/tink-soft.wav'),
  roll: staticFile('sfx/roll.wav'),
};

/** One sound effect starting at `at` (frame within the scene). Renders nothing when `on` is false. */
export const Sfx: React.FC<{name: string; src: string; at: number; volume: number; on: boolean}> = ({
  name,
  src,
  at,
  volume,
  on,
}) =>
  on ? (
    <Sequence name={`SFX ${name}`} from={Math.max(0, at)} layout="none">
      <Audio src={src} volume={volume} />
    </Sequence>
  ) : null;

/** A full-frame still of the plate, on the brand red when it has no background of its own. */
export const PlateStill: React.FC<{src: string; transparent: boolean}> = ({src, transparent}) => (
  <AbsoluteFill style={{background: transparent ? RED_GLOW : '#000'}}>
    <Img name="Plate" src={staticFile(src)} style={FILL} />
  </AbsoluteFill>
);

/** The day's penne shot, played at `speed`. */
export const FootageClip: React.FC<{footage: Footage}> = ({footage}) => {
  const frame = useCurrentFrame();
  if (footage.type === 'frames') {
    const index = Math.min(Math.floor(frame * footage.speed), footage.frameCount - 1);
    const name = String(footage.first + index).padStart(4, '0');
    return (
      <AbsoluteFill style={{background: footage.transparent ? RED_GLOW : '#000'}}>
        <Img name="Penne footage" src={staticFile(`${footage.src}/${name}.png`)} style={FILL} />
      </AbsoluteFill>
    );
  }
  return (
    <AbsoluteFill style={{background: footage.transparent ? RED_GLOW : '#000'}}>
      <Video
        name="Penne footage"
        src={staticFile(footage.src)}
        playbackRate={footage.speed}
        muted
        style={FILL}
      />
    </AbsoluteFill>
  );
};
