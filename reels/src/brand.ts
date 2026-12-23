import {loadFont as loadInter} from '@remotion/google-fonts/Inter';
import {loadFont} from '@remotion/google-fonts/Outfit';

// Big bold captions, like the reference reel.
export const {fontFamily: CAPTION_FONT} = loadFont('normal', {
  weights: ['800'],
  subsets: ['latin'],
});

// Inter is the closest free match to Apple's system font. Only used where Apple's isn't installed (GitHub's machines).
const {fontFamily: INTER} = loadInter('normal', {
  weights: ['400', '600', '700'],
  subsets: ['latin'],
});

// The profile screen uses the phone's own system font, like a real screenshot.
export const UI_FONT = `-apple-system, BlinkMacSystemFont, "SF Pro Text", ${INTER}, "Helvetica Neue", Arial, sans-serif`;

export const COLORS = {
  pomodoro: '#BE2A1C',
  white: '#FFFFFF',
  ink: '#000000',
  uiGrey: '#EFEFEF',
  uiMuted: '#737373',
};

// Same red glow as the profile picture and highlight covers.
export const RED_GLOW =
  'radial-gradient(circle at 50% 42%, #CC3523 0%, #BE2A1C 45%, #A82418 100%)';

/** Instagram's own number style: 9,999 then 10K, 12.3K, 1.2M. */
export const formatStat = (n: number): string => {
  const oneDecimal = (x: number) => (Math.floor(x * 10) / 10).toString();
  if (n < 10_000) return n.toLocaleString('en-US');
  if (n < 1_000_000) return `${oneDecimal(n / 1000)}K`;
  return `${oneDecimal(n / 1_000_000)}M`;
};

export const formatCount = (n: number): string => n.toLocaleString('en-US');
