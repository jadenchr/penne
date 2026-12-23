import React from 'react';
import {CalculateMetadataFunction, Composition, Folder} from 'remotion';
import {DailyPenne} from './DailyPenne';
import {CoverScene} from './scenes/CoverScene';
import {DropScene} from './scenes/DropScene';
import {HookScene} from './scenes/HookScene';
import {OutroScene} from './scenes/OutroScene';
import {ProfileScene} from './scenes/ProfileScene';
import {
  DailyPenneProps,
  FPS,
  HEIGHT,
  HOOK_FRAMES,
  OUTRO_FRAMES,
  PROFILE_FRAMES,
  WIDTH,
  dailyPenneSchema,
  day1Defaults,
  dropFrames,
  totalFrames,
} from './schema';

const fullLength: CalculateMetadataFunction<DailyPenneProps> = ({props}) => ({
  durationInFrames: totalFrames(props),
});

const dropLength: CalculateMetadataFunction<DailyPenneProps> = ({props}) => ({
  durationInFrames: dropFrames(props),
});

const shared = {
  fps: FPS,
  width: WIDTH,
  height: HEIGHT,
  schema: dailyPenneSchema,
  defaultProps: day1Defaults,
};

export const RemotionRoot: React.FC = () => (
  <>
    <Composition
      id="DailyPenne"
      component={DailyPenne}
      durationInFrames={totalFrames(day1Defaults)}
      calculateMetadata={fullLength}
      {...shared}
    />
    <Folder name="DailyPenne-Scenes">
      <Composition id="Hook" component={HookScene} durationInFrames={HOOK_FRAMES} {...shared} />
      <Composition id="Followers" component={ProfileScene} durationInFrames={PROFILE_FRAMES} {...shared} />
      <Composition
        id="Drop"
        component={DropScene}
        durationInFrames={dropFrames(day1Defaults)}
        calculateMetadata={dropLength}
        {...shared}
      />
      <Composition id="Cover" component={CoverScene} durationInFrames={30} {...shared} />
      <Composition id="Outro" component={OutroScene} durationInFrames={OUTRO_FRAMES} {...shared} />
    </Folder>
  </>
);
