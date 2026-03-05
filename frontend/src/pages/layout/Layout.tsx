import { useContext, useEffect, useState } from 'react'
import { Link, Outlet } from 'react-router-dom'
import { Dialog, Stack, TextField, ThemeProvider, createTheme } from '@fluentui/react'
import { CopyRegular } from '@fluentui/react-icons'

import { CosmosDBStatus } from '../../api'
import CentriaLogo from '../../assets/Centria.png'
import { HistoryButton, ShareButton } from '../../components/common/Button'
import ConsentGate from '../../components/ConsentGate/ConsentGate'
import { AppStateContext } from '../../state/AppProvider'

import styles from './Layout.module.css'

/**
 * Brand theme (uses your university palette).
 * Fluent UI components inside ThemeProvider will pick this up.
 */
const brandTheme = createTheme({
  palette: {
    // Primary brand (red)
    themePrimary: '#E10E49',
    themeLighterAlt: '#fef1f5',
    themeLighter: '#f9c8d5',
    themeLight: '#f39eb2',
    themeTertiary: '#e46b84',
    themeSecondary: '#d43a5b',
    themeDarkAlt: '#c70f40',
    themeDark: '#a90d37',
    themeDarker: '#7d0a29',

    // Neutrals
    white: '#ffffff',
    neutralLighterAlt: '#fafafa',
    neutralLighter: '#f5f5f5',
    neutralLight: '#eaeaea',
    neutralQuaternaryAlt: '#dcdcdc',
    neutralQuaternary: '#d0d0d0',
    neutralTertiaryAlt: '#c8c8c8',
    neutralTertiary: '#a6a6a6',
    neutralSecondary: '#767676',
    neutralPrimaryAlt: '#3b3b3b',
    neutralPrimary: '#1e1e1e',
    neutralDark: '#151515',
    black: '#0b0b0b'
  }
})

const PRIVACY_NOTICE_URL = import.meta.env.VITE_PRIVACY_NOTICE_URL ?? '/privacy-notice.pdf'

const Layout = () => {
  const [isSharePanelOpen, setIsSharePanelOpen] = useState<boolean>(false)
  const [copyClicked, setCopyClicked] = useState<boolean>(false)
  const [copyText, setCopyText] = useState<string>('Copy URL')
  const [shareLabel, setShareLabel] = useState<string | undefined>('Share')
  const [hideHistoryLabel, setHideHistoryLabel] = useState<string>('Hide chat history')
  const [showHistoryLabel, setShowHistoryLabel] = useState<string>('Show chat history')
  const [logo, setLogo] = useState('')
  const [hasAcceptedLegal, setHasAcceptedLegal] = useState<boolean>(false)
  const appStateContext = useContext(AppStateContext)
  const ui = appStateContext?.state.frontendSettings?.ui

  const handleShareClick = () => {
    window.open('https://net.centria.fi/en/', '_blank', 'noopener,noreferrer')
  }

  const handleSharePanelDismiss = () => {
    setIsSharePanelOpen(false)
    setCopyClicked(false)
    setCopyText('Copy URL')
  }

  const handleCopyClick = () => {
    navigator.clipboard.writeText(window.location.href)
    setCopyClicked(true)
  }

  const handleHistoryClick = () => {
    appStateContext?.dispatch({ type: 'TOGGLE_CHAT_HISTORY' })
  }

  useEffect(() => {
    if (!appStateContext?.state.isLoading) {
      setLogo(ui?.logo || CentriaLogo)
    }
  }, [appStateContext?.state.isLoading])

  useEffect(() => {
    if (copyClicked) setCopyText('Copied URL')
  }, [copyClicked])

  useEffect(() => { }, [appStateContext?.state.isCosmosDBAvailable.status])

  const handleConsentComplete = () => {
    setHasAcceptedLegal(true)
  }

  useEffect(() => {
    const handleResize = () => {
      if (window.innerWidth < 480) {
        setShareLabel(undefined)
        setHideHistoryLabel('Hide history')
        setShowHistoryLabel('Show history')
      } else {
        setShareLabel('Share')
        setHideHistoryLabel('Hide chat history')
        setShowHistoryLabel('Show chat history')
      }
    }
    window.addEventListener('resize', handleResize)
    handleResize()
    return () => window.removeEventListener('resize', handleResize)
  }, [])

  return (
    <ThemeProvider theme={brandTheme}>
      <div className={styles.layout}>
        <header className={styles.header} role="banner">
          <Stack horizontal verticalAlign="center" horizontalAlign="space-between">
          <Stack horizontal verticalAlign="center">
            <Link to="/" className={styles.headerTitleContainer}>
              <img src={logo} className={styles.headerIcon} alt={ui?.title || 'Centria'} />
              <span className={styles.headerName}>{ui?.title || 'Censtein'}</span>
            </Link>
          </Stack>

            <Stack horizontal tokens={{ childrenGap: 4 }} className={styles.shareButtonContainer}>
              {appStateContext?.state.isCosmosDBAvailable?.status !== CosmosDBStatus.NotConfigured &&
                ui?.show_chat_history_button !== false && (
                  <HistoryButton
                    onClick={handleHistoryClick}
                    text={appStateContext?.state?.isChatHistoryOpen ? hideHistoryLabel : showHistoryLabel}
                  />
                )}
              {ui?.show_share_button && <ShareButton onClick={handleShareClick} text={shareLabel} />}
            </Stack>
          </Stack>
        </header>

        <Outlet />

        <Dialog
          onDismiss={handleSharePanelDismiss}
          hidden={!isSharePanelOpen}
          styles={{
            main: [{
              selectors: {
                ['@media (min-width: 480px)']: {
                  maxWidth: '600px',
                  background: 'var(--color-bg)',
                  boxShadow: 'var(--shadow-lg)',
                  borderRadius: 'var(--radius-lg)',
                  maxHeight: '200px',
                  minHeight: '100px'
                }
              }
            }]
          }}
          dialogContentProps={{
            title: 'Share the web app',
            showCloseButton: true
          }}
        >
          <Stack horizontal verticalAlign="center" style={{ gap: '8px' }}>
            <TextField className={styles.urlTextBox} defaultValue={window.location.href} readOnly />
            <div
              className={styles.copyButtonContainer}
              role="button"
              tabIndex={0}
              aria-label="Copy"
              onClick={handleCopyClick}
              onKeyDown={e => (e.key === 'Enter' || e.key === ' ' ? handleCopyClick() : null)}
            >
              <CopyRegular className={styles.copyButton} />
              <span className={styles.copyButtonText}>{copyText}</span>
            </div>
          </Stack>
        </Dialog>
      </div>
      <ConsentGate
        visible={!hasAcceptedLegal}
        onComplete={handleConsentComplete}
        privacyNoticeUrl={PRIVACY_NOTICE_URL}
      />
    </ThemeProvider>
  )
}

export default Layout
