import { useEffect, useMemo, useState } from 'react'
import { Checkbox, Spinner, SpinnerSize } from '@fluentui/react'

import styles from './ConsentGate.module.css'

type ConsentGateProps = {
  visible: boolean
  onComplete: () => void
  privacyNoticeUrl: string
  isInitializing?: boolean
}

const termsHighlights = [
  {
    title: 'Preview experience',
    body: 'This assistant generates answers with the help of large language models. Responses may be incomplete or inaccurate. Do not paste secrets, personal health data, or examination content.'
  },
  {
    title: 'Human review',
    body: 'Conversations can be reviewed by the Centria project team to improve answer quality, safety, and auditability. Please avoid sharing anything you would not write in email.'
  },
  {
    title: 'Data responsibility',
    body: 'You remain responsible for confirming the correctness of every answer before taking action. Always verify numbers, citations, or legal language with the original sources.'
  }
]

const ConsentGate = ({ visible, onComplete, privacyNoticeUrl, isInitializing = false }: ConsentGateProps) => {
  const [termsAcknowledged, setTermsAcknowledged] = useState(false)
  const [showPrivacyNotice, setShowPrivacyNotice] = useState(false)
  const [pdfAvailable, setPdfAvailable] = useState<boolean | null>(null)

  useEffect(() => {
    if (!visible) {
      setTermsAcknowledged(false)
      setShowPrivacyNotice(false)
      setPdfAvailable(null)
    }
  }, [visible])

  useEffect(() => {
    if (!showPrivacyNotice || !visible) {
      return
    }

    let isMounted = true
    const controller = new AbortController()

    const checkPdfAvailability = async () => {
      if (!privacyNoticeUrl) {
        setPdfAvailable(false)
        return
      }

      try {
        const response = await fetch(privacyNoticeUrl, { method: 'HEAD', signal: controller.signal })
        if (isMounted) {
          setPdfAvailable(response.ok)
        }
      } catch (_err) {
        if (isMounted) {
          setPdfAvailable(false)
        }
      }
    }

    setPdfAvailable(null)
    checkPdfAvailability()

    return () => {
      isMounted = false
      controller.abort()
    }
  }, [privacyNoticeUrl, showPrivacyNotice, visible])

  const headingCopy = useMemo(
    () => ({
      title: 'Terms & Privacy',
      subtitle: 'Please accept the usage policy before entering the chat. You can open the privacy notice if needed.'
    }),
    []
  )

  if (!visible) {
    return null
  }

  return (
    <div className={styles.overlay} role="dialog" aria-modal="true" aria-label="Usage terms acknowledgement">
      <div className={styles.panel}>
        {isInitializing ? (
          <div className={styles.spinnerContainer}>
            <Spinner size={SpinnerSize.large} label="Loading launch requirements..." />
          </div>
        ) : (
          <>
            <header className={styles.header}>
              <h2 className={styles.title}>{headingCopy.title}</h2>
              <p className={styles.subtitle}>{headingCopy.subtitle}</p>
            </header>

            <div className={styles.body}>
              {termsHighlights.map(section => (
                <div key={section.title} className={styles.section}>
                  <h3 className={styles.sectionTitle}>{section.title}</h3>
                  <p className={styles.sectionBody}>{section.body}</p>
                </div>
              ))}

              <div className={styles.noticeCallout}>
                <div>
                  <strong>Privacy notice</strong>
                  <p>You can inspect Centria’s privacy statement before accepting the terms.</p>
                </div>
                <button
                  type="button"
                  className={styles.privacyToggle}
                  onClick={() => setShowPrivacyNotice(value => !value)}
                  aria-expanded={showPrivacyNotice}
                >
                  {showPrivacyNotice ? 'Hide privacy notice' : 'View privacy notice'}
                </button>
              </div>

              {showPrivacyNotice && (
                <div className={styles.pdfContainer} aria-live="polite">
                  {pdfAvailable === null ? (
                    <div className={styles.spinnerContainer}>
                      <Spinner size={SpinnerSize.large} label="Loading privacy notice..." />
                    </div>
                  ) : pdfAvailable ? (
                    <iframe
                      title="Centria privacy notice"
                      className={styles.privacyFrame}
                      src={`${privacyNoticeUrl}#view=FitH`}
                    />
                  ) : (
                    <div className={styles.pdfFallback}>
                      <strong>Privacy notice PDF not found.</strong>
                      <p>
                        Upload your PDF to <code>frontend/public/privacy-notice.pdf</code> or set{' '}
                        <code>VITE_PRIVACY_NOTICE_URL</code> to the correct location, then rebuild the app.
                      </p>
                      <a className={styles.downloadLink} href={privacyNoticeUrl} target="_blank" rel="noreferrer">
                        Try opening the configured file anyway
                      </a>
                    </div>
                  )}
                </div>
              )}

              <div className={styles.acknowledgement}>
                <Checkbox
                  label="I confirm that I have read and accept the Terms & Conditions."
                  checked={termsAcknowledged}
                  onChange={(_, checked) => setTermsAcknowledged(!!checked)}
                />
              </div>
            </div>

            <div className={styles.actions}>
              <button
                type="button"
                className={styles.primaryButton}
                disabled={!termsAcknowledged}
                onClick={onComplete}
              >
                Enter the assistant
              </button>
            </div>
          </>
        )}
      </div>
    </div>
  )
}

export default ConsentGate
