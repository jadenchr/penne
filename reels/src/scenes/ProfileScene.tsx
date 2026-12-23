import React from 'react';
import {
  AbsoluteFill,
  Easing,
  Img,
  Interactive,
  interpolate,
  staticFile,
  useCurrentFrame,
} from 'remotion';
import {ding, mouseClick, whoosh} from '@remotion/sfx';
import {COLORS, UI_FONT, formatCount, formatStat} from '../brand';
import {Caption, SFX, Sfx} from '../components';
import {DailyPenneProps} from '../schema';

// Timeline (frames within this scene)
const ZOOM_START = 18;
const ZOOM_END = 40;
const COUNT_START = 46;
const COUNT_END = 70;
const SWAP_CAPTION = 60; // "Day N" becomes "+X penne"

// Zoom: bring the followers stat (P) to the middle of the frame (T) at scale S.
const P = {x: 650, y: 440};
const T = {x: 540, y: 640};
const S = 2.5;

const ZOOM_EASE = Easing.bezier(0.65, 0, 0.35, 1);

/** The follower number on screen at a given frame of this scene. */
const countAt = (f: number, p: DailyPenneProps) =>
  Math.round(
    interpolate(f, [COUNT_START, COUNT_END], [p.previousFollowers, p.followers], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
      easing: Easing.out(Easing.cubic),
    }),
  );

const COUNT_FRAMES = Array.from({length: COUNT_END - COUNT_START + 1}, (_, i) => COUNT_START + i);

export const ProfileScene: React.FC<DailyPenneProps> = (p) => {
  const frame = useCurrentFrame();

  const shown = countAt(frame, p);
  // A click each time the number changes (at most every other frame), a ding when it lands.
  const ticks = COUNT_FRAMES.filter((f) => countAt(f, p) !== countAt(f - 1, p)).filter(
    (f, i, all) => i === 0 || f - all[i - 1] >= 2,
  );
  const landed = COUNT_FRAMES.find((f) => countAt(f, p) === p.followers) ?? COUNT_START;
  const increase = p.followers - p.previousFollowers;
  // On a day with nobody new the count stays put, so say that instead of "+0".
  const increaseText =
    increase === 0
      ? `Still ${formatCount(p.followers)} penne`
      : `${increase >= 0 ? '+' : '−'}${formatCount(Math.abs(increase))} penne`;

  return (
    <AbsoluteFill style={{background: COLORS.white}}>
      <Interactive.Div
        name="Profile zoom"
        style={{
          position: 'absolute',
          inset: 0,
          transformOrigin: '0 0',
          scale: interpolate(frame, [ZOOM_START, ZOOM_END], [1, S], {
            extrapolateLeft: 'clamp',
            extrapolateRight: 'clamp',
            easing: ZOOM_EASE,
          }),
          translate: interpolate(
            frame,
            [ZOOM_START, ZOOM_END],
            ['0px 0px', `${T.x - S * P.x}px ${T.y - S * P.y}px`],
            {extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: ZOOM_EASE},
          ),
        }}
      >
        <ProfileHeader {...p} followersShown={shown} bumpAt={landed} />
      </Interactive.Div>

      <Caption
        text={frame < SWAP_CAPTION ? `Day ${p.day}` : increaseText}
        from={frame < SWAP_CAPTION ? 0 : SWAP_CAPTION}
        size={increase === 0 && frame >= SWAP_CAPTION ? 125 : 150}
        top={1250}
        color={COLORS.ink}
        shadow={false}
      />

      <Sfx name="Cut whoosh" src={whoosh} at={0} volume={0.6} on={p.sfx} />
      <Sfx name="Zoom whoosh" src={whoosh} at={ZOOM_START + 2} volume={0.4} on={p.sfx} />
      {ticks.map((f) => (
        <Sfx key={f} name="Count click" src={mouseClick} at={f} volume={0.45} on={p.sfx} />
      ))}
      <Sfx name="Count ding" src={ding} at={landed} volume={0.45} on={p.sfx && increase !== 0} />
      <Sfx name="Increase pop" src={SFX.pop} at={SWAP_CAPTION} volume={0.7} on={p.sfx} />
    </AbsoluteFill>
  );
};

/** A recreation of the top of the Instagram profile screen. */
const ProfileHeader: React.FC<DailyPenneProps & {followersShown: number; bumpAt: number}> = (p) => {
  const frame = useCurrentFrame();
  const bioTop = 590;
  const buttonsTop = bioTop + p.bio.length * 54 + 44;
  const plural = (n: number, one: string, many: string) => (n === 1 ? one : many);
  // Everything except the name and stats fades as the camera zooms in, so the caption has clean space.
  const chrome = interpolate(frame, [ZOOM_START, ZOOM_START + 14], [1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  return (
    <div style={{position: 'absolute', inset: 0, fontFamily: UI_FONT, color: COLORS.ink}}>
      <div style={{position: 'absolute', inset: 0, opacity: chrome}}>
      {/* Top bar */}
      <div style={{position: 'absolute', left: 48, top: 150, display: 'flex', alignItems: 'center', gap: 14}}>
        <span style={{fontSize: 58, fontWeight: 700, letterSpacing: '-0.01em'}}>{p.handle}</span>
        <svg width="34" height="34" viewBox="0 0 24 24">
          <path d="M5 9l7 7 7-7" fill="none" stroke={COLORS.ink} strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </div>
      <svg style={{position: 'absolute', right: 150, top: 152}} width="64" height="64" viewBox="0 0 24 24">
        <rect x="3" y="3" width="18" height="18" rx="5" fill="none" stroke={COLORS.ink} strokeWidth="1.9" />
        <path d="M12 8v8M8 12h8" stroke={COLORS.ink} strokeWidth="1.9" strokeLinecap="round" />
      </svg>
      <svg style={{position: 'absolute', right: 48, top: 152}} width="64" height="64" viewBox="0 0 24 24">
        <path d="M4 6h16M4 12h16M4 18h16" stroke={COLORS.ink} strokeWidth="2" strokeLinecap="round" />
      </svg>
      </div>

      {/* Avatar, name and stats */}
      <Img
        name="Avatar"
        src={staticFile(p.avatar)}
        style={{position: 'absolute', left: 48, top: 300, width: 250, height: 250, borderRadius: '50%'}}
      />
      <div style={{position: 'absolute', left: 340, top: 312, fontSize: 44, fontWeight: 600}}>{p.name}</div>
      <Stat left={340} value={formatStat(p.posts)} label={plural(p.posts, 'post', 'posts')} />
      <Stat
        left={560}
        value={formatStat(p.followersShown)}
        label={plural(p.followersShown, 'follower', 'followers')}
        bump={interpolate(frame, [p.bumpAt, p.bumpAt + 5, p.bumpAt + 14], [1, 1.18, 1], {
          extrapolateLeft: 'clamp',
          extrapolateRight: 'clamp',
        })}
      />
      <Stat left={790} value={formatStat(p.following)} label="following" />

      <div style={{position: 'absolute', inset: 0, opacity: chrome}}>
      {/* Bio */}
      <div style={{position: 'absolute', left: 48, right: 48, top: bioTop, fontSize: 40, lineHeight: '54px'}}>
        {p.bio.map((line) => (
          <div key={line}>{line}</div>
        ))}
      </div>

      {/* Buttons */}
      <div style={{position: 'absolute', left: 48, right: 48, top: buttonsTop, display: 'flex', gap: 14, height: 90}}>
        {['Edit profile', 'Share profile'].map((label) => (
          <div
            key={label}
            style={{flex: 1, background: COLORS.uiGrey, borderRadius: 20, display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 38, fontWeight: 600}}
          >
            {label}
          </div>
        ))}
        <div style={{width: 96, background: COLORS.uiGrey, borderRadius: 20, display: 'flex', alignItems: 'center', justifyContent: 'center'}}>
          <svg width="46" height="46" viewBox="0 0 24 24">
            <circle cx="10" cy="8" r="3.6" fill="none" stroke={COLORS.ink} strokeWidth="1.9" />
            <path d="M3.5 19.5c.8-3.4 3.4-5.2 6.5-5.2s5.7 1.8 6.5 5.2" fill="none" stroke={COLORS.ink} strokeWidth="1.9" strokeLinecap="round" />
            <path d="M19 8v6M16 11h6" stroke={COLORS.ink} strokeWidth="1.9" strokeLinecap="round" />
          </svg>
        </div>
      </div>
      </div>
    </div>
  );
};

const Stat: React.FC<{left: number; value: string; label: string; bump?: number}> = ({left, value, label, bump = 1}) => (
  <div style={{position: 'absolute', left, top: 380}}>
    <div style={{fontSize: 50, fontWeight: 700, lineHeight: '60px', transformOrigin: '0 50%', scale: String(bump)}}>
      {value}
    </div>
    <div style={{fontSize: 40, lineHeight: '50px'}}>{label}</div>
  </div>
);
