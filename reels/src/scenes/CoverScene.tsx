import React from 'react';
import {AbsoluteFill} from 'remotion';
import {formatCount} from '../brand';
import {Caption, PlateStill} from '../components';
import {DailyPenneProps} from '../schema';

// Grid cover for days after Day 1: the finished plate with its count and day.
export const CoverScene: React.FC<DailyPenneProps> = (p) => (
  <AbsoluteFill>
    <PlateStill src={p.finalStill} transparent={p.footage.transparent} />
    <Caption text={`${formatCount(p.followers)} penne`} from={0} size={150} top={480} color="#FFFFFF" shadow />
    <Caption text={`DAY ${p.day}`} from={0} size={64} top={670} color="#FFFFFF" shadow />
  </AbsoluteFill>
);
