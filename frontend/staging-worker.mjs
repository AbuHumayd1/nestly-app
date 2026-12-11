import handler from './.open-next/worker.js';
import { protectStaging } from './staging-access.mjs';
export default {fetch: protectStaging(handler)};
