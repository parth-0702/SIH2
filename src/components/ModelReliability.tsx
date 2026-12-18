import { useId, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import diagram from '../../docs/IDRiD-reliability.png';
import './model-reliability.css';

export function ModelReliability() {
  const dialog = useRef<HTMLDialogElement>(null);
  const title = useId();
  const [opened, setOpened] = useState(false);
  return <>
    <button type="button" className="reliability-trigger" aria-haspopup="dialog"
      onClick={() => { setOpened(true); dialog.current?.showModal(); }}>
      Model reliability
    </button>
    {createPortal(
      <dialog ref={dialog} aria-labelledby={title} className="reliability-dialog">
        <header>
          <h2 id={title}>Confidence calibration</h2>
          <button type="button" onClick={() => dialog.current?.close()}>Close</button>
        </header>
        <p>On 101 held-out IDRiD images, temperature scaling reduced expected calibration
          error from <strong>36.52% to 18.47%</strong>. The APTOS-trained EfficientNet-B4
          model graded 41 images correctly both times.</p>
        {opened && <a href={diagram} target="_blank" rel="noopener noreferrer">
          <img src={diagram} alt="Reliability diagram comparing confidence with observed accuracy before and after scaling. Several bins remain below the perfect calibration line." />
          Open full-size diagram
        </a>}
        <p>Average confidence after scaling was 52.46%, above the observed accuracy of 40.59%.
          These results describe the test set. Review each eye independently.</p>
      </dialog>, document.body)}
  </>;
}
