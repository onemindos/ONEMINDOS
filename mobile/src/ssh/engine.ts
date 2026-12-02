// SPDX-License-Identifier: Apache-2.0
// The SSH engine seam (G9). The terminal screen, key, enrolment, mesh rule and audit report are all here;
// the piece that speaks the SSH protocol is a native module the build plugs in with `setSshEngine`.
// UNVERIFIED / DECISION FOR ZEUS: the only maintained open-licence React Native SSH client found
// (@dylankenneally/react-native-ssh-sftp, MIT) does NOT check the server's host key and needs a forked iOS pod,
// so it is not added to this build. Until an engine is chosen the screen says so plainly and never connects.
export interface SshSession {
  onData(cb: (text: string) => void): void;
  onClose(cb: (reason?: string) => void): void;
  write(text: string): Promise<void>;
  close(): Promise<void>;
}

export interface SshEngine {
  connect(opts: { host: string; port: number; user: string; privateKey: string }): Promise<SshSession>;
}

let engine: SshEngine | null = null;

export function setSshEngine(e: SshEngine | null): void {
  engine = e;
}

export function getSshEngine(): SshEngine | null {
  return engine;
}
