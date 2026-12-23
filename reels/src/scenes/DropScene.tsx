import {whoosh} from '@remotion/sfx';
import React from 'react';
import {AbsoluteFill, useCurrentFrame} from 'remotion';
import {FootageClip, SFX, Sfx} from '../components';
import {NameTags} from '../NameTags';
import {DailyPenneProps, sceneFrameOf} from '../schema';

// The day's new penne fall onto the plate: a swish on the way down,
// a ceramic "tink" on each contact, then the ridges rattling as it rolls.
export const DropScene: React.FC<DailyPenneProps> = (p) => {
  const frame = useCurrentFrame();
  const hits = p.impacts.map((impact) => ({...impact, at: sceneFrameOf(p.footage, impact.frame)}));
  return (
    <AbsoluteFill>
      <FootageClip footage={p.footage} />
      <NameTags tags={p.nameTags} index={Math.floor(frame * p.footage.speed)} />
      {hits.length > 0 ? (
        <Sfx name="Fall swish" src={whoosh} at={hits[0].at - 5} volume={0.3} on={p.sfx} />
      ) : null}
      {hits.map((hit, i) => (
        <Sfx
          key={hit.frame}
          name={hit.strength >= 0.6 ? 'Plate hit' : 'Plate tap'}
          src={hit.strength >= 0.6 ? SFX.tinks[i % SFX.tinks.length] : SFX.tinkSoft}
          at={hit.at}
          volume={hit.strength}
          on={p.sfx}
        />
      ))}
      {hits.length > 0 ? (
        <Sfx name="Ridge rattle" src={SFX.roll} at={hits[0].at + 2} volume={0.35} on={p.sfx} />
      ) : null}
    </AbsoluteFill>
  );
};
