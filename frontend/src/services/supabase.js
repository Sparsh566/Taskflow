import { createClient } from '@supabase/supabase-js';

const supabaseUrl = import.meta.env.VITE_SUPABASE_URL;
const supabaseAnonKey = import.meta.env.VITE_SUPABASE_ANON_KEY;

/**
 * Public Supabase Auth client (anon key ONLY — never expose service_role key).
 * Returns null if Supabase env vars are not configured (e.g. offline local dev).
 */
export const supabase =
  supabaseUrl && supabaseAnonKey
    ? createClient(supabaseUrl, supabaseAnonKey, {
        auth: {
          autoRefreshToken: true,
          persistSession: true,
          detectSessionInUrl: true,
        },
      })
    : null;

export const isSupabaseAuthEnabled = () => Boolean(supabase);
export const isDemoMode = () => import.meta.env.VITE_DEMO_MODE === 'true';
