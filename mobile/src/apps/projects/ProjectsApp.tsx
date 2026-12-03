// SPDX-License-Identifier: Apache-2.0
// Projects (Work, G6d): the box's work projects and the open tasks in one of them, read only.
// Creating and editing stays on the dashboard Work screen. Everything shown is what `/v1/work/*` returned.
import { useState } from 'react';
import { Text, View } from 'react-native';
import { OP } from '../../api/client';
import { arr, obj, str, useHubRead } from '../../lib/hubRead';
import { EmptyState, ListRow } from '../../ui/atlas';
import { Badge, Button, Card, H2, P, s } from '../../ui/bits';
import { font, useTheme } from '../../ui/theme';
import { ReadGate } from '../../screens/HubRead';

const AI: Record<string, string> = { none: 'AI: no access', read: 'AI: can read', work: 'AI: can work' };
const STATUS: Record<string, string> = { todo: 'To do', in_progress: 'In progress', done: 'Done' };

function Tasks({ id, name, back }: { id: string; name: string; back: () => void }) {
  const t = useTheme();
  const read = useHubRead(`/v1/work/tasks?project_id=${encodeURIComponent(id)}&limit=100`, OP.workTasks);
  return (
    <View style={{ gap: 12 }} testID="project-tasks">
      <Button variant="secondary" label="All projects" onPress={back} />
      <H2>{name}</H2>
      <ReadGate read={read} what="this project's tasks">
        {(d) => {
          const rows = (Array.isArray(d) ? d : arr(obj(d).items ?? obj(d).tasks)).map(obj);
          if (rows.length === 0) return <EmptyState title="No tasks yet" hint="Add one on the dashboard Work screen." />;
          return <>{rows.map((k) => (
            <Card key={str(k.id)} testID={`task-${str(k.id)}`}>
              <View style={s.row}>
                <Text style={{ color: t.text, fontSize: font.md, flexShrink: 1, textDecorationLine: k.status === 'done' ? 'line-through' : 'none' }}>{str(k.title) ?? 'Untitled'}</Text>
                <Badge label={STATUS[String(k.status)] ?? String(k.status ?? 'todo')} tone={k.status === 'done' ? 'ok' : k.status === 'in_progress' ? 'info' : 'neutral'} />
              </View>
              {str(k.due_at) ? <P muted small>{`Due ${new Date(String(k.due_at)).toLocaleDateString()}`}</P> : null}
            </Card>
          ))}</>;
        }}
      </ReadGate>
    </View>
  );
}

export function ProjectsApp() {
  const read = useHubRead('/v1/work/projects', OP.workProjects);
  const [open, setOpen] = useState<{ id: string; name: string }>();
  if (open) return <Tasks id={open.id} name={open.name} back={() => setOpen(undefined)} />;
  return (
    <ReadGate read={read} what="projects" absent="This box does not serve Work projects to the phone yet. Nothing is shown rather than a guess.">
      {(d) => {
        const rows = arr(d).map(obj).filter((p) => str(p.id));
        if (rows.length === 0) return <EmptyState testID="projects-empty" title="No projects yet" hint="Create one on the dashboard Work screen and it appears here." />;
        return <>{rows.map((p) => (
          <ListRow key={str(p.id)} testID={`project-${str(p.id)}`} title={str(p.name) ?? 'Project'} detail={AI[String(p.ai_access)] ?? undefined}
            trailing={<Text>›</Text>} onPress={() => setOpen({ id: String(p.id), name: str(p.name) ?? 'Project' })} />
        ))}</>;
      }}
    </ReadGate>
  );
}
