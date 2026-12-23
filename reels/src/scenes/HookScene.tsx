import React from 'react';
import {AbsoluteFill, useCurrentFrame} from 'remotion';
import {Caption, PlateStill, SFX, Sfx} from '../components';
import {DailyPenneProps} from '../schema';

// Day 1: empty plate for a beat, then the penne and "1 follower = 1 penne" land together.
// Later days stay on yesterday's plate, so the new pile isn't given away.
const POP = 10;

export const HookScene: React.FC<DailyPenneProps> = (p) => {
  const frame = useCurrentFrame();
  return (
    <AbsoluteFill>
      <PlateStill
        src={p.day > 1 || frame < POP ? p.firstStill : p.finalStill}
        transparent={p.footage.transparent}
      />
      <Caption text={p.hookText} from={POP} size={132} top={430} color="#FFFFFF" shadow />
      <Sfx name="Hook pop" src={SFX.pop} at={POP} volume={0.8} on={p.sfx} />
    </AbsoluteFill>
  );
};
