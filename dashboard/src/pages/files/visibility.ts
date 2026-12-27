// SPDX-License-Identifier: Apache-2.0
// Older gateways omit the mark. These basename rules match the Files discovery contract.
const systemName = /^(?:\.ds_store|\._[^/]*|thumbs\.db|desktop\.ini|\.\~lock\.[^/]*#|~\$[^/]+|\.trash-[0-9]+)$/i;

export function systemArtifact(path: string) {
  return path.split('/').some(part => systemName.test(part));
}

export function hiddenPath(path: string) {
  return path.split('/').some(part => part.startsWith('.') || systemName.test(part));
}

export function showEntry(entry: { path: string; name: string; hidden?: boolean }, shown: boolean) {
  return shown || (entry.hidden !== true && !hiddenPath(entry.path) && !hiddenPath(entry.name));
}

export function showDiscovery(path: string, shown: boolean) {
  return !systemArtifact(path) && (shown || !hiddenPath(path));
}
