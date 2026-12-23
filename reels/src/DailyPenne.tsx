import React from 'react';
import {Series} from 'remotion';
import {DropScene} from './scenes/DropScene';
import {HookScene} from './scenes/HookScene';
import {OutroScene} from './scenes/OutroScene';
import {ProfileScene} from './scenes/ProfileScene';
import {DailyPenneProps, dropFrames} from './schema';

// Hook -> follower count -> the increase -> the penne -> sign-off.
export const DailyPenne: React.FC<DailyPenneProps> = (p) => (
  <Series>
    <Series.Sequence name="Hook" durationInFrames={78}>
      <HookScene {...p} />
    </Series.Sequence>
    <Series.Sequence name="Followers" durationInFrames={96}>
      <ProfileScene {...p} />
    </Series.Sequence>
    <Series.Sequence name="Drop" durationInFrames={dropFrames(p)}>
      <DropScene {...p} />
    </Series.Sequence>
    <Series.Sequence name="Outro" durationInFrames={66}>
      <OutroScene {...p} />
    </Series.Sequence>
  </Series>
);
