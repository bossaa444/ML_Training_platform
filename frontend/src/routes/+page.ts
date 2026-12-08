import { redirect } from '@sveltejs/kit';
import type { PageLoad } from './$types';

// The first thing a team member needs is the list of datasets.
export const load: PageLoad = () => {
  redirect(307, '/datasets');
};
