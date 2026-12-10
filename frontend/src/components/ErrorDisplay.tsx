import { AlertCircle } from 'lucide-react';

interface ErrorDisplayProps {
  message: string;
  onRetry?: () => void;
}

export const ErrorDisplay = ({ message, onRetry }: ErrorDisplayProps) => {
  return (
    <div className="bg-slate-900/60 backdrop-blur-md border border-red-500/50 rounded-xl p-4 mb-4">
      <div className="flex items-center gap-3 text-red-400">
        <AlertCircle size={20} />
        <div>
          <div className="font-semibold text-sm">Error</div>
          <div className="text-xs text-gray-400">{message}</div>
        </div>
      </div>
      {onRetry && (
        <button
          onClick={onRetry}
          className="mt-3 px-4 py-2 bg-red-500/20 border border-red-500 text-red-400 rounded-lg hover:bg-red-500/30 transition-colors text-sm"
        >
          Retry
        </button>
      )}
    </div>
  );
};
