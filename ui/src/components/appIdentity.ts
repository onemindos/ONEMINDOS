// SPDX-License-Identifier: Apache-2.0
import type { CategorySlug } from '../store/types';
import type { AppGlyphName } from './appGlyphNames';

export const APP_FAMILIES = ['Everyday', 'Talk', 'Family and home', 'Photos and media', 'Work', 'AI', 'Your box'] as const;
export type AppFamily = typeof APP_FAMILIES[number];

export interface AppIdentity {
  readonly id: string;
  readonly name: string;
  readonly icon: AppGlyphName;
  readonly colors: readonly [string, string];
  readonly family: AppFamily;
}

function identity(id: string, name: string, icon: AppGlyphName, family: AppFamily, light: string, dark: string): AppIdentity {
  return { id, name, icon, family, colors: [light, dark] };
}

/** Presentation for OneMind apps. The screen and hub registries still determine what may open. */
export const APP_IDENTITIES: readonly AppIdentity[] = [
  identity('notes', 'Notes', 'NotePencil', 'Everyday', '#7758d5', '#4930a4'),
  identity('calendar', 'Calendar', 'CalendarDots', 'Everyday', '#a77a28', '#795210'),
  identity('contacts', 'Contacts', 'AddressBook', 'Everyday', '#208d75', '#0d5a50'),
  identity('clock', 'Clock', 'Clock', 'Everyday', '#637491', '#3a4866'),
  identity('calculator', 'Calculator', 'Calculator', 'Everyday', '#9060c1', '#63339b'),
  identity('weather', 'Weather', 'CloudSun', 'Everyday', '#287eb8', '#195480'),
  identity('news', 'News', 'Newspaper', 'Everyday', '#5d679c', '#383f76'),
  identity('find', 'Find', 'MapPin', 'Everyday', '#3d8d43', '#216431'),
  identity('files', 'Files', 'Folder', 'Everyday', '#287dcc', '#204e9d'),
  identity('search', 'Search', 'MagnifyingGlass', 'Everyday', '#675fd6', '#473da2'),
  identity('mail', 'Mail', 'Envelope', 'Talk', '#3586ba', '#225d91'),
  identity('messages', 'Messages', 'ChatCircle', 'Talk', '#248977', '#165b57'),
  identity('calls', 'Calls', 'Phone', 'Talk', '#556ac9', '#35399c'),
  identity('nearby', 'Nearby Share', 'ShareNetwork', 'Talk', '#237b9b', '#16496e'),
  identity('home', 'Home', 'House', 'Family and home', '#b46d26', '#854713'),
  identity('family', 'Family', 'UsersThree', 'Family and home', '#a75499', '#743875'),
  identity('map', 'OneMap', 'MapTrifold', 'Family and home', '#3b8746', '#255b35'),
  identity('cameras', 'Cameras', 'VideoCamera', 'Family and home', '#23859a', '#125467'),
  identity('health', 'Health', 'Heartbeat', 'Family and home', '#a15182', '#6e325f'),
  identity('wellness', 'Wellness', 'Heart', 'Family and home', '#678539', '#425e22'),
  identity('photos', 'Photos', 'Images', 'Photos and media', '#ac7520', '#795114'),
  identity('media', 'Media', 'FilmSlate', 'Photos and media', '#6769c6', '#3c3993'),
  identity('recorder', 'Recorder', 'Microphone', 'Photos and media', '#9c577e', '#69335a'),
  identity('oneradio', 'OneRadio', 'Radio', 'Photos and media', '#477aac', '#245581'),
  identity('library', 'Library', 'Books', 'Photos and media', '#8c7442', '#61512c'),
  identity('work', 'Projects', 'Kanban', 'Work', '#188b91', '#126064'),
  identity('boards', 'Boards', 'Chalkboard', 'Work', '#676fbe', '#404789'),
  identity('dashboards', 'Dashboards', 'ChartLineUp', 'Work', '#557d38', '#345923'),
  identity('vault', 'Vault', 'Vault', 'Work', '#82699f', '#544371'),
  identity('legacy', 'Legacy', 'Sparkle', 'AI', '#6f5ab5', '#443382'),
  identity('agents', 'AI & Agents', 'Robot', 'AI', '#925195', '#683469'),
  identity('automation', 'Automation', 'FlowArrow', 'AI', '#307f87', '#1f565c'),
  identity('onemcp', 'OneMCP', 'PlugsConnected', 'AI', '#6366af', '#3b4185'),
  identity('studio', 'Studio', 'CubeFocus', 'AI', '#9361ae', '#684280'),
  identity('ask', 'Ask', 'ChatTeardropText', 'AI', '#5d75b2', '#394c82'),
  identity('approvals', 'Approvals', 'SealCheck', 'Your box', '#967224', '#6b4e14'),
  identity('activity', 'Activity', 'Pulse', 'Your box', '#327a9e', '#1f4b6c'),
  identity('alerts', 'Alerts', 'Bell', 'Your box', '#ab732d', '#78501d'),
  identity('apps', 'Apps', 'SquaresFour', 'Your box', '#975294', '#652b68'),
  identity('backups', 'Backups', 'Archive', 'Your box', '#a46b3c', '#71401e'),
  identity('fabric', 'Fabric', 'Graph', 'Your box', '#355eae', '#203b76'),
  identity('feed', 'Feed', 'Rss', 'Your box', '#a66f41', '#754a2a'),
  identity('file-sharing', 'File sharing', 'FolderSimpleStar', 'Your box', '#408877', '#295e53'),
  identity('help', 'Help', 'Question', 'Your box', '#596faa', '#3c4f88'),
  identity('tips', 'Tips', 'Lightbulb', 'Your box', '#987b26', '#6b5317'),
  identity('market', 'Market', 'Storefront', 'Your box', '#795ca9', '#513985'),
  identity('modes', 'Modes', 'MoonStars', 'Your box', '#6672a7', '#414d7b'),
  identity('network', 'Network', 'WifiHigh', 'Your box', '#36758e', '#1b4d64'),
  identity('spatial', 'Spatial diagnostics', 'Scan', 'Your box', '#436880', '#31435d'),
  identity('settings', 'Settings', 'GearSix', 'Your box', '#647588', '#414e5e'),
  identity('stop', 'Stop', 'Octagon', 'Your box', '#b42318', '#7a170f'),
  identity('terminal', 'Terminal', 'Terminal', 'Your box', '#566379', '#303e53'),
  identity('updates', 'Updates', 'ArrowCircleUp', 'Your box', '#4562a9', '#283f79'),
  identity('tak', 'TAK', 'Crosshair', 'Your box', '#6d7c37', '#495826'),
  identity('world', 'World', 'Globe', 'Your box', '#317eae', '#235778'),
  identity('graph', 'Links', 'LinkSimple', 'Your box', '#566cac', '#3a4b80'),
  identity('daily-ops', 'Daily Ops', 'ListChecks', 'Your box', '#448473', '#2b594f'),
];

/** Retain the identity when an inventory uses the former ID for the same app. */
const aliases: ReadonlyMap<string, string> = new Map([['onemap', 'map'], ['projects', 'work']]);
const byId: ReadonlyMap<string, AppIdentity> = new Map(APP_IDENTITIES.map(app => [app.id, app]));

export function getAppIdentity(id: string): AppIdentity | undefined {
  return byId.get(aliases.get(id) ?? id);
}

type CategoryTile = Pick<AppIdentity, 'icon' | 'colors'>;

const CATEGORY_TILES: Record<CategorySlug, CategoryTile> = {
  home: { icon: 'House', colors: ['#ac7229', '#784a1a'] },
  files: { icon: 'Folder', colors: ['#387bb5', '#244e8c'] },
  media: { icon: 'FilmSlate', colors: ['#6e60b0', '#483a83'] },
  notes: { icon: 'NotePencil', colors: ['#875aaf', '#5e3e87'] },
  productivity: { icon: 'Kanban', colors: ['#1b8b89', '#125951'] },
  communication: { icon: 'ChatCircle', colors: ['#347fb5', '#21577e'] },
  ai: { icon: 'Robot', colors: ['#8953a5', '#643b7e'] },
  automation: { icon: 'FlowArrow', colors: ['#348b6e', '#246148'] },
  network: { icon: 'WifiHigh', colors: ['#357e99', '#225364'] },
  monitoring: { icon: 'ChartLineUp', colors: ['#4c8242', '#325b2e'] },
  news: { icon: 'Newspaper', colors: ['#605c9d', '#3e3c6e'] },
  developer: { icon: 'Terminal', colors: ['#5d6d89', '#354054'] },
  family: { icon: 'UsersThree', colors: ['#9f5792', '#6c3965'] },
  finance: { icon: 'Vault', colors: ['#577e47', '#3a5d2f'] },
  learning: { icon: 'Books', colors: ['#8c7442', '#61512c'] },
  field: { icon: 'MapTrifold', colors: ['#598340', '#375b2b'] },
};

const generic: CategoryTile = { icon: 'SquaresFour', colors: ['#647588', '#414e5e'] };

export function appCategoryTile(category: string | null | undefined): CategoryTile {
  return category && Object.hasOwn(CATEGORY_TILES, category) ? CATEGORY_TILES[category as CategorySlug] : generic;
}
