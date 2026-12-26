import React from 'react';
import { AlertTriangle, RefreshCw } from 'lucide-react';

export default class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false, errorMessage: '' };
  }

  static getDerivedStateFromError(error) {
    return {
      hasError: true,
      errorMessage: error?.message || 'An unexpected rendering error occurred.',
    };
  }

  componentDidCatch(error, info) {
    console.error('TaskFlow UI ErrorBoundary caught error:', error, info);
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="min-h-screen w-full bg-[#f6f4ee] flex items-center justify-center p-6 font-['Inter']">
          <div className="max-w-md w-full rounded-2xl bg-white border border-[#e8e4da] shadow-lg p-8 text-center space-y-4">
            <div className="w-12 h-12 mx-auto rounded-full bg-rose-50 border border-rose-200 flex items-center justify-center text-rose-600">
              <AlertTriangle className="w-6 h-6" />
            </div>
            <h1 className="text-xl font-black text-slate-900 font-['Outfit']">
              Something went wrong
            </h1>
            <p className="text-xs text-slate-500 leading-relaxed">
              {this.state.errorMessage}
            </p>
            <button
              type="button"
              onClick={() => window.location.reload()}
              className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-[#141518] text-white text-xs font-bold hover:bg-slate-800"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              Reload TaskFlow
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
