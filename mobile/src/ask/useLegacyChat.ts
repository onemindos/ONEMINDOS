// SPDX-License-Identifier: Apache-2.0
// One Legacy conversation, shared by the Ask tab and the talk view (P4). It streams each answer with its sources, and
// when the box's conversation is full (5 turns) it carries on in a linked one: the box writes the recap, so nothing is lost.
import { useCallback, useEffect, useRef, useState } from 'react';
import { ApiError } from '../api/types';
import { useSignedIn } from '../session';
import { isConversationFull, nextTurnBody } from '../talk/talk';
import { uuidv4 } from '../lib/uuid';
import { applyEvent, askFailure, emptyAnswer, userMessage, type ChatMessage } from './legacy';

export interface Sent {
  /** The finished answer text; empty if the turn failed. */
  answer: string;
  failed: boolean;
}

export function useLegacyChat() {
  const { api } = useSignedIn();
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [busy, setBusy] = useState(false);
  const [notSetUp, setNotSetUp] = useState('');
  const [continued, setContinued] = useState(0);
  const conversation = useRef<string | undefined>(undefined);
  const turns = useRef(0);
  const abort = useRef<AbortController | undefined>(undefined);
  const running = useRef(false);

  useEffect(() => () => abort.current?.abort(), []);

  const patch = useCallback((id: string, f: (m: ChatMessage) => ChatMessage) => {
    setMessages((all) => all.map((m) => (m.id === id ? f(m) : m)));
  }, []);

  /** Ask one question. `spoken` marks it as said aloud, which is the only case an answer may be read aloud. */
  const send = useCallback(async (prompt: string, spoken = false): Promise<Sent> => {
    const text = prompt.trim();
    if (!text || running.current || !api.legacyTurn) return { answer: '', failed: true };
    running.current = true;
    const answer = emptyAnswer(uuidv4());
    setMessages((all) => [...all, { ...userMessage(uuidv4(), text), spoken }, { ...answer, spoken }]);
    setBusy(true);
    abort.current = new AbortController();
    const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC';
    let written = '';
    let failed = false;
    const run = async (forceCarry: boolean) => {
      const body = nextTurnBody(text, conversation.current, turns.current, timezone, forceCarry);
      const carrying = body.continue_from !== undefined;
      for await (const e of api.legacyTurn!(body, uuidv4(), abort.current!.signal)) {
        if (e.type === 'text') written += e.text ?? '';
        if (e.type === 'done' && e.conversation_id) {
          conversation.current = e.conversation_id;
          turns.current = carrying ? 1 : turns.current + 1;
          if (carrying) setContinued((n) => n + 1);
        }
        patch(answer.id, (m) => applyEvent(m, e));
      }
    };
    try {
      try {
        await run(false);
      } catch (e) {
        // The box counts turns too: if it says this one is full, carry on in a linked conversation, once.
        if (e instanceof ApiError && isConversationFull(e.status, e.message) && conversation.current) await run(true);
        else throw e;
      }
      patch(answer.id, (m) => (m.streaming ? { ...m, streaming: false } : m));
    } catch (e) {
      failed = true;
      const err = e instanceof ApiError ? e : undefined;
      if (err?.status === 503) setNotSetUp(askFailure(503, err.code));
      patch(answer.id, (m) => ({ ...m, streaming: false, error: askFailure(err?.status, err?.code) }));
    } finally {
      setBusy(false);
      running.current = false;
    }
    return { answer: failed ? '' : written, failed };
  }, [api, patch]);

  const stop = useCallback(() => abort.current?.abort(), []);
  return { messages, busy, notSetUp, continued, send, stop };
}
