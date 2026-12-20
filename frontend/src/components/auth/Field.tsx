type Props = React.InputHTMLAttributes<HTMLInputElement> & { label: string };

export function Field({ label, id, ...props }: Props) {
  const inputId = id ?? props.name;

  return (
    <div>
      <label htmlFor={inputId} className="mb-1.5 block text-xs font-medium text-slate-400">
        {label}
      </label>
      <input
        id={inputId}
        {...props}
        className="w-full rounded-xl border border-white/[0.1] bg-white/[0.03] px-3.5 py-3 text-sm text-slate-100 outline-none placeholder:text-slate-600 focus:border-cyan-300/40 focus:ring-2 focus:ring-cyan-300/10"
      />
    </div>
  );
}