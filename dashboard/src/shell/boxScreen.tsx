// SPDX-License-Identifier: Apache-2.0
// The box's own screen (WO-75): one place that knows whether this page is on it, and what the box has there.
// The hub decides, never the address: GET /v1/instance/screen answers OneMind's page on that screen and says 404 to
// everyone else. Until it has answered, and everywhere else, `useBoxScreen()` is undefined and nothing is added.
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { useToast } from '@onemind/ui';
import { OneMindError, type OneMind, type components } from '@onemind/sdk';
import { ApiError } from '../api/types';
import { sessionLapsed, useGateway, viaSdk } from '../lib/gateway';
import { useSession, useSignedIn } from '../session';
import { useShell } from './Shell';
import { requestNativeScreenLock } from './lock/state';

type Answer = components['schemas']['BoxScreen'];
export type BoxProgram = Answer['programs'][number];
export type DebianApp = NonNullable<Answer['desktop_apps']>[number];
type ProgramTarget = BoxProgram | `desktop:${string}`;

/** What each program is called: on its tile, and at the start of a sentence. */
export const PROGRAM_LABELS: Record<BoxProgram, string> = { browser: 'Browser', terminal: 'Terminal', files: 'Files on this computer' };
const SUBJECT: Record<BoxProgram, string> = { browser: 'The browser', terminal: 'The terminal', files: 'Files on this computer' };

/** On the box's screen: often enough for a pulled cable or an empty battery to show soon. */
export const ASK_MS = 15_000;
/** Everywhere else the answer hardly ever changes. */
export const ASK_ELSEWHERE_MS = 5 * 60_000;
/** Without a new answer for this long, the last battery and network are no longer shown. The page looks when it asks: 45 to 60 seconds. */
export const TOO_OLD_MS = 45_000;
/** The hub says within 4.5 seconds that a program did not open; a hub that says nothing gets no longer than this. */
export const OPEN_TIMEOUT_MS = 4_800;

export interface BoxScreen extends Answer {
  /** Programs this person asked for that have not answered yet. */
  opening: readonly ProgramTarget[];
  /** The program that opened last; a new object each time. */
  opened?: { program: BoxProgram };
  open: (program: BoxProgram) => void;
  openDebianApp: (app: DebianApp) => void;
}

const Ctx = createContext<BoxScreen | undefined>(undefined);

/** The box's own screen, or undefined when this page is not on it (or the hub has not said so yet). */
export function useBoxScreen(): BoxScreen | undefined {
  return useContext(Ctx);
}

export function useScreenProgramCount() {
  const { token, mock } = useSignedIn();
  const gateway = useGateway(token);
  return useCallback(async (): Promise<number | undefined> => {
    if (mock) return undefined;
    try {
      const answer = await gateway.call<Pick<Answer, 'open_program_count'>>({
        method: 'GET', path: '/v1/instance/screen?count_programs=true', retry: false, timeoutMs: 1_500,
      });
      const count = answer?.open_program_count;
      return typeof count === 'number' && Number.isSafeInteger(count) && count >= 0 ? count : undefined;
    } catch {
      return undefined;
    }
  }, [gateway, mock]);
}

async function read(client: OneMind): Promise<Answer> {
  const value = await viaSdk(() => client.call<Partial<Answer> | undefined>({ method: 'GET', path: '/v1/instance/screen' }));
  if (!Array.isArray(value?.programs)) throw new ApiError(200, 'unknown', 'The hub returned an invalid answer about its screen.');
  const { battery, network } = value;
  return {
    programs: value.programs.filter((name) => Object.hasOwn(PROGRAM_LABELS, name)),
    battery: typeof battery?.percent === 'number' ? battery : null,
    network: network ?? null,
    desktop_apps: Array.isArray(value.desktop_apps) ? value.desktop_apps : [],
    recovery_gesture: typeof value.recovery_gesture === 'string' ? value.recovery_gesture : null,
  };
}

/** One sentence that says which program did not open, and why when the hub gave a reason a person can act on. */
export function failureSentence(program: BoxProgram, error: unknown): string {
  const { status, reason } = error instanceof OneMindError || error instanceof ApiError ? error : { status: 0, reason: undefined };
  const because = reason === 'screen_locked' ? ' because the screen is locked'
    : reason === 'not_signed_in_here' ? ' because you are not signed in on this screen'
      : reason === 'owner_only' ? ' because only an owner can open it'
        : reason === 'not_offered' ? ' because this screen cannot open programs now'
          : status === 429 ? ' because another program is still opening' : '';
  return `${SUBJECT[program]} did not open${because}.`;
}

export function BoxScreenProvider({ children }: { children: ReactNode }) {
  const { token, mock } = useSignedIn();
  const { signOut } = useSession();
  const { role } = useShell();
  const gateway = useGateway(token);
  const toast = useToast();
  const [answer, setAnswer] = useState<Answer>();
  const [opening, setOpening] = useState<readonly ProgramTarget[]>([]);
  const [opened, setOpened] = useState<{ program: BoxProgram }>();

  useEffect(() => {
    setAnswer(undefined);
    if (mock) return;
    let alive = true;
    let asking = false;
    let wasHere = false;
    let answeredAt = 0;
    let timer: number | undefined;
    const ask = async () => {
      window.clearTimeout(timer);
      if (asking || document.visibilityState === 'hidden') return;
      asking = true;
      let next = ASK_MS;
      try {
        const now = await read(gateway);
        if (!alive) return;
        wasHere = true;
        answeredAt = Date.now();
        setAnswer(now);
      } catch (e) {
        if (!alive) return;
        if (e instanceof ApiError && e.status === 404) {
          setAnswer(undefined);
          if (!wasHere) next = ASK_ELSEWHERE_MS;
        } else if (Date.now() - answeredAt > TOO_OLD_MS) {
          setAnswer((last) => last && { ...last, battery: null, network: null, desktop_apps: [] });
        }
      } finally {
        asking = false;
        if (alive) timer = window.setTimeout(() => void ask(), next);
      }
    };
    const seen = () => void ask();
    void ask();
    document.addEventListener('visibilitychange', seen);
    return () => {
      alive = false;
      window.clearTimeout(timer);
      document.removeEventListener('visibilitychange', seen);
    };
  }, [gateway, mock]);

  const recoveryToast = useRef<number>(undefined);
  const recoverScreen = useCallback(() => {
    if (recoveryToast.current !== undefined) toast.dismiss(recoveryToast.current);
    recoveryToast.current = toast.show({
      tone: 'bad', title: 'Sign in again to open programs on this screen.', body: 'Unsaved text will be lost.',
      action: { label: 'Lock the screen', onClick: () => {
        void requestNativeScreenLock().catch(() => false).then((locked) => {
          if (!locked) toast.show({ tone: 'bad', title: 'Could not lock the screen.' });
        });
      } },
    });
    return recoveryToast.current;
  }, [toast]);
  useEffect(() => () => {
    if (recoveryToast.current !== undefined) toast.dismiss(recoveryToast.current);
  }, [toast]);
  const lastGesture = useRef<string>(undefined);
  useEffect(() => {
    const gesture = answer?.recovery_gesture;
    if (typeof gesture === 'string' && gesture !== lastGesture.current) {
      lastGesture.current = gesture;
      recoverScreen();
    }
  }, [answer?.recovery_gesture, recoverScreen]);

  const pending = useRef(new Set<ProgramTarget>());
  const lastFailure = useRef<number>(undefined);
  const open = useCallback(async (program: ProgramTarget, app?: DebianApp) => {
    if (pending.current.has(program)) return;
    pending.current.add(program);
    setOpening([...pending.current]);
    if (lastFailure.current !== undefined) toast.dismiss(lastFailure.current);
    try {
      await gateway.call({ method: 'POST', path: '/v1/instance/screen/open', body: { program }, retry: false, timeoutMs: OPEN_TIMEOUT_MS });
      if (program === 'browser' || program === 'terminal' || program === 'files') setOpened({ program });
    } catch (e) {
      if (sessionLapsed(e)) signOut();
      else if ((e instanceof OneMindError || e instanceof ApiError) && e.reason === 'native_unlock_required') {
        lastFailure.current = recoverScreen();
      } else {
        const title = program === 'browser' || program === 'terminal' || program === 'files'
          ? failureSentence(program, e) : `${app?.name ?? 'The Debian app'} did not open.`;
        lastFailure.current = toast.show({ tone: 'bad', title });
      }
    } finally {
      pending.current.delete(program);
      setOpening([...pending.current]);
    }
  }, [gateway, recoverScreen, signOut, toast]);

  const value = useMemo<BoxScreen | undefined>(() => answer && {
    ...answer,
    programs: answer.programs.filter((name) => name !== 'terminal' || role === 'owner'),
    desktop_apps: role === 'owner' ? answer.desktop_apps : [],
    opening, opened, open: (program) => void open(program),
    openDebianApp: (app) => void open(`desktop:${app.id}`, app),
  }, [answer, role, opening, opened, open]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
