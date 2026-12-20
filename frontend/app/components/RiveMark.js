'use client';

import { useRive } from '@rive-app/react-canvas';

export default function RiveMark({ src }) {
  const { RiveComponent } = useRive({ src, autoplay: true });
  return <RiveComponent className="rive-mark" aria-hidden="true" />;
}
