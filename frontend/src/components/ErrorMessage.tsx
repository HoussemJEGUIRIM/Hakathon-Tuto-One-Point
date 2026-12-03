interface Props {
  error: unknown;
}

export function ErrorMessage({ error }: Props) {
  if (!error) return null;
  const message = error instanceof Error ? error.message : String(error);
  return (
    <p className="alert alert--error" role="alert">
      {message}
    </p>
  );
}
