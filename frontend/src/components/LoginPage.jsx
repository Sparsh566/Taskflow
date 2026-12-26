import React, { useState } from 'react';
import {
  ShieldCheck,
  Lock,
  Mail,
  ArrowRight,
  RefreshCw,
  KeyRound,
  Eye,
  EyeOff,
  AlertCircle,
  CheckCircle2,
} from 'lucide-react';
import { api, setAuthToken } from '../services/api';
import { supabase, isSupabaseAuthEnabled, isDemoMode } from '../services/supabase';

function GoogleIcon() {
  return (
    <svg className="w-4 h-4" viewBox="0 0 24 24">
      <path
        fill="#4285F4"
        d="M23.745 12.27c0-.7-.06-1.4-.19-2.07H12v4.51h6.6c-.29 1.52-1.14 2.82-2.4 3.68v3.05h3.88c2.27-2.09 3.665-5.17 3.665-9.17z"
      />
      <path
        fill="#34A853"
        d="M12 24c3.24 0 5.95-1.08 7.93-2.91l-3.88-3.05c-1.08.72-2.45 1.16-4.05 1.16-3.12 0-5.77-2.1-6.72-4.93H1.25v3.15C3.26 21.36 7.33 24 12 24z"
      />
      <path
        fill="#FBBC05"
        d="M5.28 14.27c-.25-.72-.38-1.49-.38-2.27s.13-1.55.38-2.27V6.58H1.25C.45 8.18 0 9.99 0 12s.45 3.82 1.25 5.42l4.03-3.15z"
      />
      <path
        fill="#EA4335"
        d="M12 4.75c1.77 0 3.35.61 4.6 1.8l3.42-3.42C17.95 1.19 15.24 0 12 0 7.33 0 3.26 2.64 1.25 6.58l4.03 3.15c.95-2.83 3.6-4.98 6.72-4.98z"
      />
    </svg>
  );
}

export default function LoginPage({ onLoginSuccess }) {
  const supabaseEnabled = isSupabaseAuthEnabled();
  const demoEnabled = isDemoMode();

  const [mode, setMode] = useState('credentials'); // 'credentials' | 'recovery' | 'mfa' | 'sandbox'
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [mfaFactorId, setMfaFactorId] = useState(null);
  const [mfaCode, setMfaCode] = useState('');
  const [loading, setLoading] = useState(false);
  const [sandboxLoadingRole, setSandboxLoadingRole] = useState(null);
  const [error, setError] = useState(null);
  const [info, setInfo] = useState(null);

  const completeBackendSession = async (accessToken) => {
    setAuthToken(accessToken);
    const user = await api.getMe();
    onLoginSuccess(user, accessToken);
  };

  const handleDirectLogin = async (e) => {
    e.preventDefault();
    if (!email.trim() || !password) {
      setError('Please provide both email and password.');
      return;
    }

    setError(null);
    setInfo(null);
    setLoading(true);

    try {
      if (supabaseEnabled) {
        const { data, error: authErr } = await supabase.auth.signInWithPassword({
          email: email.trim(),
          password,
        });
        if (authErr) throw authErr;

        // Check if user has a verified TOTP factor requiring MFA step-up (aal2)
        const { data: aalData } = await supabase.auth.mfa.getAuthenticatorAssuranceLevel();
        if (aalData?.nextLevel === 'aal2' && aalData?.currentLevel !== 'aal2') {
          const { data: factors } = await supabase.auth.mfa.listFactors();
          const totpFactor = factors?.totp?.find((f) => f.status === 'verified');
          if (totpFactor) {
            setMfaFactorId(totpFactor.id);
            setMode('mfa');
            setLoading(false);
            return;
          }
        }

        await completeBackendSession(data.session.access_token);
      } else {
        const data = await api.login(email.trim(), password);
        setAuthToken(data.access_token);
        onLoginSuccess(data.user, data.access_token);
      }
    } catch (err) {
      setError(err.message || 'Incorrect email or password.');
    } finally {
      setLoading(false);
    }
  };

  const handleMfaVerify = async (e) => {
    e.preventDefault();
    if (!mfaFactorId || !mfaCode.trim()) {
      setError('Enter the 6-digit code from your authenticator app.');
      return;
    }
    setError(null);
    setLoading(true);
    try {
      const { data: challenge, error: challengeErr } = await supabase.auth.mfa.challenge({
        factorId: mfaFactorId,
      });
      if (challengeErr) throw challengeErr;

      const { error: verifyErr } = await supabase.auth.mfa.verify({
        factorId: mfaFactorId,
        challengeId: challenge.id,
        code: mfaCode.trim(),
      });
      if (verifyErr) throw verifyErr;

      const { data: sessionData } = await supabase.auth.getSession();
      if (!sessionData?.session?.access_token) {
        throw new Error('Could not establish verified MFA session.');
      }
      await completeBackendSession(sessionData.session.access_token);
    } catch (err) {
      setError(err.message || 'Invalid verification code.');
    } finally {
      setLoading(false);
    }
  };

  const handleGoogleOAuth = async () => {
    setError(null);
    setInfo(null);
    if (!supabaseEnabled) {
      setError('Google OAuth requires Supabase Auth configuration (VITE_SUPABASE_URL & VITE_SUPABASE_ANON_KEY).');
      return;
    }
    try {
      setLoading(true);
      const { error: oauthErr } = await supabase.auth.signInWithOAuth({
        provider: 'google',
        options: { redirectTo: window.location.origin },
      });
      if (oauthErr) throw oauthErr;
    } catch (err) {
      setError(err.message || 'Could not start Google Sign-In.');
      setLoading(false);
    }
  };

  const handlePasswordReset = async (e) => {
    e.preventDefault();
    if (!email.trim()) {
      setError('Enter your email address to receive a recovery link.');
      return;
    }
    setError(null);
    setInfo(null);
    if (!supabaseEnabled) {
      setError('Password recovery requires Supabase Auth configuration.');
      return;
    }
    try {
      setLoading(true);
      const { error: resetErr } = await supabase.auth.resetPasswordForEmail(email.trim(), {
        redirectTo: window.location.origin,
      });
      if (resetErr) throw resetErr;
      setInfo('If an account exists for that email, a password recovery link has been sent.');
    } catch (err) {
      setError(err.message || 'Failed to send password recovery email.');
    } finally {
      setLoading(false);
    }
  };

  const handleSandboxLaunch = async (personaEmail, roleKey) => {
    if (!demoEnabled) return;
    setError(null);
    setSandboxLoadingRole(roleKey);
    try {
      const data = await api.switchPersona(personaEmail);
      setAuthToken(data.access_token);
      onLoginSuccess(data.user, data.access_token);
    } catch (err) {
      setError(err.message || 'Demo sandbox persona switching is disabled.');
    } finally {
      setSandboxLoadingRole(null);
    }
  };

  return (
    <div className="min-h-screen w-full bg-[#f6f4ee] flex items-center justify-center p-4 sm:p-6 font-['Inter'] text-slate-900">
      <div className="w-full max-w-md rounded-2xl bg-white border border-[#e8e4da] shadow-xl p-7 sm:p-8 space-y-6">
        <div className="space-y-1.5">
          <div className="inline-flex items-center gap-2 px-2.5 py-1 rounded-full bg-[#141518] text-white text-[11px] font-bold tracking-wide">
            <ShieldCheck className="w-3.5 h-3.5 text-emerald-400" />
            <span>TaskFlow</span>
          </div>
          <h1 className="text-2xl font-black tracking-tight text-slate-900 font-['Outfit']">
            {mode === 'mfa'
              ? 'Two-Factor Verification'
              : mode === 'recovery'
              ? 'Reset Your Password'
              : 'Sign in to TaskFlow'}
          </h1>
          <p className="text-xs text-slate-500">
            Evidence-driven work verification &amp; multi-tenant task intelligence.
          </p>
        </div>

        {demoEnabled && mode !== 'mfa' && (
          <div className="flex rounded-xl bg-slate-100 p-1 text-xs font-semibold">
            <button
              type="button"
              onClick={() => setMode('credentials')}
              className={`flex-1 py-1.5 rounded-lg transition-colors ${
                mode !== 'sandbox' ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500'
              }`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => setMode('sandbox')}
              className={`flex-1 py-1.5 rounded-lg transition-colors ${
                mode === 'sandbox' ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500'
              }`}
            >
              Demo Sandbox
            </button>
          </div>
        )}

        {error && (
          <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs flex items-start gap-2">
            <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
            <span>{error}</span>
          </div>
        )}

        {info && (
          <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs flex items-start gap-2">
            <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" />
            <span>{info}</span>
          </div>
        )}

        {mode === 'credentials' && (
          <form onSubmit={handleDirectLogin} className="space-y-4">
            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1">Email</label>
              <div className="relative">
                <Mail className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@company.com"
                  className="w-full pl-9 pr-3 py-2.5 rounded-xl bg-slate-50 border border-slate-200 text-xs focus:outline-none focus:border-slate-800"
                />
              </div>
            </div>

            <div>
              <div className="flex items-center justify-between mb-1">
                <label className="text-xs font-bold text-slate-700">Password</label>
                {supabaseEnabled && (
                  <button
                    type="button"
                    onClick={() => {
                      setError(null);
                      setInfo(null);
                      setMode('recovery');
                    }}
                    className="text-[11px] font-semibold text-slate-500 hover:text-slate-900"
                  >
                    Forgot password?
                  </button>
                )}
              </div>
              <div className="relative">
                <Lock className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  type={showPassword ? 'text' : 'password'}
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••••••"
                  className="w-full pl-9 pr-9 py-2.5 rounded-xl bg-slate-50 border border-slate-200 text-xs focus:outline-none focus:border-slate-800"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((prev) => !prev)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600"
                  aria-label="Toggle password visibility"
                >
                  {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full flex items-center justify-center gap-2 py-2.5 rounded-xl bg-[#141518] text-white text-xs font-bold hover:bg-slate-800 disabled:opacity-50"
            >
              {loading ? <RefreshCw className="w-4 h-4 animate-spin" /> : <ArrowRight className="w-4 h-4" />}
              <span>{loading ? 'Signing in...' : 'Sign In'}</span>
            </button>

            <div className="relative py-1">
              <div className="border-t border-slate-200" />
              <span className="absolute left-1/2 -translate-x-1/2 -top-1.5 bg-white px-2 text-[10px] font-semibold text-slate-400 uppercase">
                or
              </span>
            </div>

            <button
              type="button"
              onClick={handleGoogleOAuth}
              disabled={loading}
              className="w-full flex items-center justify-center gap-2 py-2.5 rounded-xl bg-white border border-slate-200 hover:bg-slate-50 text-slate-800 text-xs font-semibold disabled:opacity-50"
            >
              <GoogleIcon />
              <span>Continue with Google</span>
            </button>

            {supabaseEnabled && (
              <p className="text-[11px] text-center text-emerald-700 font-medium">
                Secured with Supabase Auth (JWKS + MFA)
              </p>
            )}
          </form>
        )}

        {mode === 'mfa' && (
          <form onSubmit={handleMfaVerify} className="space-y-4">
            <p className="text-xs text-slate-600">
              Enter the 6-digit verification code from your authenticator app to complete sign-in.
            </p>
            <div className="relative">
              <KeyRound className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                inputMode="numeric"
                autoComplete="one-time-code"
                required
                maxLength={6}
                value={mfaCode}
                onChange={(e) => setMfaCode(e.target.value.replace(/\D/g, ''))}
                placeholder="000000"
                className="w-full pl-9 pr-3 py-2.5 rounded-xl bg-slate-50 border border-slate-200 text-sm tracking-widest font-mono focus:outline-none focus:border-slate-800"
              />
            </div>
            <button
              type="submit"
              disabled={loading}
              className="w-full flex items-center justify-center gap-2 py-2.5 rounded-xl bg-[#141518] text-white text-xs font-bold hover:bg-slate-800 disabled:opacity-50"
            >
              {loading ? <RefreshCw className="w-4 h-4 animate-spin" /> : <ShieldCheck className="w-4 h-4" />}
              <span>{loading ? 'Verifying...' : 'Verify Code'}</span>
            </button>
            <button
              type="button"
              onClick={() => {
                setMode('credentials');
                setMfaCode('');
                setError(null);
              }}
              className="w-full text-xs text-slate-500 hover:text-slate-800"
            >
              Back to Sign In
            </button>
          </form>
        )}

        {mode === 'recovery' && (
          <form onSubmit={handlePasswordReset} className="space-y-4">
            <p className="text-xs text-slate-600">
              Enter your account email and we will send a password recovery link.
            </p>
            <div className="relative">
              <Mail className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@company.com"
                className="w-full pl-9 pr-3 py-2.5 rounded-xl bg-slate-50 border border-slate-200 text-xs focus:outline-none focus:border-slate-800"
              />
            </div>
            <button
              type="submit"
              disabled={loading}
              className="w-full py-2.5 rounded-xl bg-[#141518] text-white text-xs font-bold hover:bg-slate-800 disabled:opacity-50"
            >
              {loading ? 'Sending...' : 'Send Recovery Link'}
            </button>
            <button
              type="button"
              onClick={() => {
                setMode('credentials');
                setError(null);
                setInfo(null);
              }}
              className="w-full text-xs text-slate-500 hover:text-slate-800"
            >
              Back to Sign In
            </button>
          </form>
        )}

        {mode === 'sandbox' && demoEnabled && (
          <div className="space-y-3">
            {[
              { email: 'sarah.chen@taskflow.dev', roleKey: 'manager_sarah', label: 'Sarah Chen — Tech Lead' },
              { email: 'marcus.vance@taskflow.dev', roleKey: 'manager_marcus', label: 'Marcus Vance — Operations' },
              { email: 'alex.dev@taskflow.dev', roleKey: 'employee', label: 'Alex Rivera — Engineer' },
            ].map((p) => (
              <button
                key={p.email}
                type="button"
                disabled={Boolean(sandboxLoadingRole)}
                onClick={() => handleSandboxLaunch(p.email, p.roleKey)}
                className="w-full flex items-center justify-between p-3.5 rounded-xl bg-slate-50 hover:bg-slate-100 border border-slate-200 text-xs font-semibold text-slate-800 disabled:opacity-50"
              >
                <span>{p.label}</span>
                {sandboxLoadingRole === p.roleKey ? (
                  <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                ) : (
                  <ArrowRight className="w-3.5 h-3.5 text-slate-400" />
                )}
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
