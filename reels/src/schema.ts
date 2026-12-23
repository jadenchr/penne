import {z} from 'zod';

// The penne shot for the day: either a folder of transparent PNG frames
// (from Blender) or a normal video clip (filmed or rendered).
export const footageSchema = z.object({
  type: z.enum(['frames', 'video']),
  src: z.string(), // folder or file inside public/
  first: z.number().int().min(0), // frames: number of the first PNG, e.g. 4 for 0004.png
  frameCount: z.number().int().min(1), // length of the source clip in frames at 30 fps
  speed: z.number().min(0.25).max(4), // 1.5 = play 1.5x faster than rendered
  transparent: z.boolean(), // true: draw the brand red behind it
});

// A moment the penne hits the plate, in the footage's own frame numbers (30 fps).
export const impactSchema = z.object({
  frame: z.number().int().min(0),
  strength: z.number().min(0).max(1),
});

// A follower's name and where their penne is in every footage frame (0-1 from the top left).
export const nameTagSchema = z.object({
  name: z.string(),
  path: z.array(z.tuple([z.number(), z.number()])).min(1),
});

export const dailyPenneSchema = z.object({
  day: z.number().int().min(1),
  previousFollowers: z.number().int().min(0),
  followers: z.number().int().min(0),
  posts: z.number().int().min(0),
  following: z.number().int().min(0),
  handle: z.string(),
  name: z.string(),
  bio: z.array(z.string()),
  avatar: z.string(),
  hookText: z.string(), // lines separated by \n
  outroText: z.string(),
  firstStill: z.string(), // the plate before the penne arrives
  finalStill: z.string(), // the penne at rest; also the hook and outro background
  footage: footageSchema,
  impacts: z.array(impactSchema), // where the plate "tink" sounds play
  sfx: z.boolean(),
  nameTags: z.array(nameTagSchema), // names shown on the new penne
  askText: z.string(), // smaller line under the sign-off; empty for none
});

export type DailyPenneProps = z.infer<typeof dailyPenneSchema>;
export type Footage = z.infer<typeof footageSchema>;
export type Impact = z.infer<typeof impactSchema>;
export type NameTag = z.infer<typeof nameTagSchema>;

/** The frame within the drop scene where a footage frame is first shown. */
export const sceneFrameOf = (footage: Footage, sourceFrame: number) =>
  Math.ceil((sourceFrame - footage.first) / footage.speed);

export const day1Defaults: DailyPenneProps = {
  day: 1,
  previousFollowers: 0,
  followers: 1,
  posts: 0,
  following: 0,
  handle: 'everypennecounts',
  name: 'Every Penne Counts',
  bio: ['1 follower = 1 penne 🍝', 'Next stop: one billion'],
  avatar: 'brand/profile-picture.png',
  hookText: '1 follower\n=\n1 penne',
  outroText: 'See you tomorrow!',
  firstStill: 'footage/day-001/0004.png',
  finalStill: 'footage/day-001/0129.png',
  footage: {
    type: 'frames',
    src: 'footage/day-001',
    first: 4,
    frameCount: 126,
    speed: 1.5,
    transparent: true,
  },
  // Frame 14 is tracked from the 3D drop; the softer tap 3 frames later is a guess, added for feel.
  impacts: [
    {frame: 14, strength: 1},
    {frame: 17, strength: 0.45},
  ],
  sfx: true,
  nameTags: [],
  askText: '',
};

export const FPS = 30;
export const WIDTH = 1080;
export const HEIGHT = 1920;

// Fixed scene lengths in frames; the drop scene follows the footage.
export const HOOK_FRAMES = 78;
export const PROFILE_FRAMES = 96;
export const OUTRO_FRAMES = 66;

export const dropFrames = (p: DailyPenneProps) =>
  Math.ceil(p.footage.frameCount / p.footage.speed);

export const totalFrames = (p: DailyPenneProps) =>
  HOOK_FRAMES + PROFILE_FRAMES + dropFrames(p) + OUTRO_FRAMES;
