import SendIcon from '@mui/icons-material/ArrowUpward'
import MicIcon from '@mui/icons-material/MicOutlined'
import StopIcon from '@mui/icons-material/StopOutlined'
import Box from '@mui/material/Box'
import IconButton from '@mui/material/IconButton'
import TextField from '@mui/material/TextField'
import Typography from '@mui/material/Typography'
import { type FormEvent, type KeyboardEvent, useEffect, useRef, useState } from 'react'

import {
  detectSpeechLocale,
  initialSpeechLocale,
  type BrowserRecognition,
  type SpeechLocale,
  recognitionClass,
} from './speech'

const MAX_LENGTH = 1000 // the backend's limit

interface ComposerProps {
  label: string
  /** The genie is answering: typing is fine, sending has to wait. */
  waiting: boolean
  initialText?: string
  autoFocus?: boolean
  onSend: (message: string) => void
}

/** One-line message composer. Enter sends; the mic transcript stays editable. */
export default function Composer({
  label,
  waiting,
  initialText = '',
  autoFocus,
  onSend,
}: ComposerProps) {
  const [text, setText] = useState(initialText)
  const [detectedLanguage, setDetectedLanguage] = useState<SpeechLocale>(() =>
    initialSpeechLocale(typeof navigator === 'undefined' ? 'en-IN' : navigator.language),
  )
  const [listening, setListening] = useState(false)
  const [voiceError, setVoiceError] = useState('')
  const recognizer = useRef<BrowserRecognition | null>(null)
  const message = text.trim()

  useEffect(() => () => recognizer.current?.stop(), [])

  function toggleMicrophone() {
    if (recognizer.current) {
      recognizer.current.stop()
      recognizer.current = null
      setListening(false)
      return
    }
    const Recognition = recognitionClass()
    if (!Recognition) return
    const instance = new Recognition()
    // The browser API needs one locale per capture. Start with the browser's
    // locale, then keep using the last recognized locale for the next capture.
    instance.lang = detectedLanguage
    instance.continuous = false
    instance.interimResults = false
    instance.onresult = (event) => {
      const heard = event.results[0]?.[0]?.transcript?.trim()
      if (heard) {
        setText((current) => `${current}${current ? ' ' : ''}${heard}`.slice(0, MAX_LENGTH))
        setDetectedLanguage(detectSpeechLocale(heard))
      }
    }
    instance.onerror = (event) => {
      setVoiceError(
        event.error === 'not-allowed' || event.error === 'service-not-allowed'
          ? 'Microphone permission was denied. You can type instead.'
          : 'Speech recognition stopped. You can type instead.',
      )
    }
    instance.onend = () => {
      recognizer.current = null
      setListening(false)
    }
    try {
      recognizer.current = instance
      instance.start()
      setListening(true)
      setVoiceError('')
    } catch {
      recognizer.current = null
      setVoiceError('Microphone unavailable. You can type instead.')
    }
  }

  function send(event: FormEvent | KeyboardEvent) {
    event.preventDefault()
    if (!message || waiting) return
    onSend(message)
    setText('')
  }

  return (
    <Box
      component="form"
      aria-label="Message the genie"
      onSubmit={send}
      sx={{
        position: 'relative',
        display: 'grid',
        gap: 0.75,
      }}
    >
      <Box
        sx={{
          display: 'flex',
          alignItems: 'center',
          gap: { xs: 0.25, sm: 0.75 },
          p: 0.65,
          border: 1,
          borderColor: 'divider',
          borderRadius: 4,
          bgcolor: 'background.paper',
          boxShadow: '0 8px 28px rgba(12, 28, 18, 0.07)',
          transition: 'border-color 140ms ease, box-shadow 140ms ease',
          '&:focus-within': {
            borderColor: 'primary.main',
            boxShadow: '0 0 0 3px rgba(var(--mui-palette-primary-mainChannel) / 0.13)',
          },
        }}
      >
        <TextField
          variant="standard"
          autoFocus={autoFocus}
          placeholder={label}
          value={text}
          onChange={(event) => setText(event.target.value)}
          onKeyDown={(event) => {
            // While a Hindi or other input method is composing, Enter picks a word.
            if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
              send(event)
            }
          }}
          slotProps={{
            htmlInput: { 'aria-label': label, maxLength: MAX_LENGTH },
            input: { disableUnderline: true },
          }}
          sx={{
            flex: '1 1 auto',
            minWidth: 0,
            '& .MuiInputBase-root': { minHeight: 48, px: 1.25 },
            '& .MuiInputBase-input': { py: 1.25, minWidth: 0 },
          }}
        />
        {recognitionClass() ? (
          <IconButton
            type="button"
            aria-label={listening ? 'Stop microphone' : 'Use microphone'}
            onClick={toggleMicrophone}
            aria-pressed={listening}
            sx={{
              width: 42,
              height: 42,
              flexShrink: 0,
              color: listening ? 'error.main' : 'text.secondary',
            }}
          >
            {listening ? <StopIcon /> : <MicIcon />}
          </IconButton>
        ) : null}
        <IconButton
          type="submit"
          aria-label="Send"
          disabled={!message || waiting}
          sx={{
            width: 44,
            height: 44,
            flexShrink: 0,
            borderRadius: 3,
            bgcolor: 'secondary.main',
            color: 'secondary.contrastText',
            '&:hover': { bgcolor: 'secondary.dark' },
            '&.Mui-disabled': { bgcolor: 'action.disabledBackground' },
          }}
        >
          <SendIcon />
        </IconButton>
      </Box>
      {voiceError ? (
        <Typography color="error" role="alert" sx={{ px: 1 }}>
          {voiceError}
        </Typography>
      ) : null}
      {listening ? (
        <Typography role="status" sx={{ px: 1 }}>
          Listening…
        </Typography>
      ) : null}
    </Box>
  )
}
