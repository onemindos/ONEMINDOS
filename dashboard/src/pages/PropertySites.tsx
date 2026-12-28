// SPDX-License-Identifier: Apache-2.0
import type { components } from '@onemind/sdk';
import { Card } from '@onemind/ui';
import { Link } from 'react-router';
import { useGateway, viaSdk } from '../lib/gateway';
import { usePoll } from '../lib/hooks';
import { useSignedIn } from '../session';
import { Load } from './parts';

type Project = components['schemas']['Project'];

export function PropertySites() {
  const { token } = useSignedIn();
  const client = useGateway(token);
  const properties = usePoll(async () => {
    // Work returns only projects visible to this member. OneMap alone does not apply that filter.
    const projects = await viaSdk(() => client.call<Project[]>({ method: 'GET', path: '/v1/work/projects' }));
    const bySite = new Map<string, Project[]>();
    for (const project of projects) {
      if (!project.place_id) continue;
      const group = bySite.get(project.place_id) ?? [];
      group.push(project);
      bySite.set(project.place_id, group);
    }
    if (bySite.size === 0) return [];
    const sites = await viaSdk(() => client.maps.sites());
    return sites.flatMap((site) => {
      const linked = bySite.get(site.id);
      return linked ? [{ id: site.id, name: site.name, projects: linked }] : [];
    });
  });

  return (
    <Card title="Property sites">
      <p>OneMap sites linked to your Work projects.</p>
      <Load res={properties.error ? { ...properties, data: undefined } : properties} what="Reading property sites">
        {(sites) => sites.length === 0 ? (
          <p>No sites are linked to your projects. You can link a site in <Link to="/work">Work</Link>.</p>
        ) : (
          <ul>
            {sites.map((site) => (
              <li key={site.id}>
                <Link to={`/map?site=${encodeURIComponent(site.id)}`}>{site.name}</Link>
                <ul aria-label={`${site.name} projects`}>
                  {site.projects.map((project) => <li key={project.id}>{project.name}</li>)}
                </ul>
              </li>
            ))}
          </ul>
        )}
      </Load>
      <p>Finance figures are unavailable for this Space.</p>
    </Card>
  );
}
