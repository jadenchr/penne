import React from 'react';
import {AbsoluteFill} from 'remotion';
import {Caption, PlateStill, SFX, Sfx} from '../components';
import {NameTags} from '../NameTags';
import {DailyPenneProps} from '../schema';

// The penne at rest, then the sign-off.
export const OutroScene: React.FC<DailyPenneProps> = (p) => (
  <AbsoluteFill>
    <PlateStill src={p.finalStill} transparent={p.footage.transparent} />
    <NameTags tags={p.nameTags} index={Infinity} />
    <Caption text={p.outroText} from={6} size={96} top={400} color="#FFFFFF" shadow />
    {p.askText ? <Caption text={p.askText} from={14} size={60} top={525} color="#FFFFFF" shadow /> : null}
    <Sfx name="Sign-off pop" src={SFX.pop} at={6} volume={0.5} on={p.sfx} />
  </AbsoluteFill>
);
