import React, { useState, useEffect, useRef } from 'react';
import {
  Typography,
  Paper,
  TextField,
  Box,
  Select,
  MenuItem,
  FormControl,
  InputLabel,
  CircularProgress,
  Alert,
  Divider,
  Chip,
  Stack,
  Card,
  CardContent,
  Avatar,
  IconButton,
  Tooltip,
  Fade,
  Grow,
  Container,
  useTheme,
  alpha,
  Skeleton,
  Button,
} from '@mui/material';
import {
  Send as SendIcon,
  History as HistoryIcon,
  Psychology as PsychologyIcon,
  SmartToy as SmartToyIcon,
  Person as PersonIcon,
  AccessTime as AccessTimeIcon,
  AutoAwesome as AutoAwesomeIcon,
  Clear as ClearIcon,
  Lightbulb as LightbulbIcon,
  CheckCircle as CheckCircleIcon,
  AddCircle as AddCircleIcon,
} from '@mui/icons-material';
import { styled } from '@mui/material/styles';
import api from '../config/api';

// Styled components for a modern look
const StyledPaper = styled(Paper)(({ theme }) => ({
  backgroundColor: theme.palette.mode === 'light' ? '#ffffff' : '#1e1e1e',
  borderRadius: theme.spacing(2),
  border: `1px solid ${theme.palette.mode === 'light' ? '#e0e0e0' : '#424242'}`,
  transition: 'all 0.3s ease',
  boxShadow: theme.palette.mode === 'light' ? theme.shadows[1] : theme.shadows[3],
  '&:hover': {
    boxShadow: theme.palette.mode === 'light' ? theme.shadows[4] : theme.shadows[6],
  },
}));

const MessageBubble = styled(Box)<{ isUser?: boolean }>(({ theme, isUser }) => ({
  maxWidth: '85%',
  marginBottom: theme.spacing(2),
  display: 'flex',
  flexDirection: isUser ? 'row-reverse' : 'row',
  gap: theme.spacing(1.5),
  animation: 'fadeIn 0.3s ease',
  '@keyframes fadeIn': {
    from: { opacity: 0, transform: 'translateY(10px)' },
    to: { opacity: 1, transform: 'translateY(0)' },
  },
}));

const MessageContent = styled(Paper)<{ isUser?: boolean }>(({ theme, isUser }) => ({
  padding: theme.spacing(2, 2.5),
  borderRadius: theme.spacing(2),
  backgroundColor: isUser
    ? theme.palette.primary.main
    : theme.palette.mode === 'light' ? '#f5f5f5' : '#2a2a2a',
  color: isUser ? theme.palette.primary.contrastText : theme.palette.mode === 'light' ? '#000000' : '#ffffff',
  boxShadow: theme.shadows[1],
  position: 'relative',
  '&::before': {
    content: '""',
    position: 'absolute',
    top: '50%',
    transform: 'translateY(-50%)',
    width: 0,
    height: 0,
    borderStyle: 'solid',
    ...(isUser ? {
      right: -8,
      borderWidth: '8px 0 8px 8px',
      borderColor: `transparent transparent transparent ${theme.palette.primary.main}`,
    } : {
      left: -8,
      borderWidth: '8px 8px 8px 0',
      borderColor: theme.palette.mode === 'light' ? 'transparent #f5f5f5 transparent transparent' : 'transparent #2a2a2a transparent transparent',
    }),
  },
}));

const HistoryItem = styled(Card)<{ active?: boolean }>(({ theme, active }) => ({
  marginBottom: theme.spacing(1),
  cursor: 'pointer',
  transition: 'all 0.2s ease',
  backgroundColor: active
    ? alpha(theme.palette.primary.main, 0.1)
    : theme.palette.background.paper,
  border: `1px solid ${active ? theme.palette.primary.main : 'transparent'}`,
  '&:hover': {
    transform: 'translateX(-4px)',
    boxShadow: theme.shadows[3],
    borderColor: theme.palette.primary.light,
  },
}));

const StyledTextField = styled(TextField)(({ theme }) => ({
  '& .MuiOutlinedInput-root': {
    borderRadius: theme.spacing(3),
    backgroundColor: theme.palette.mode === 'light' ? '#f8f8f8' : '#2d2d2d',
    color: theme.palette.mode === 'light' ? '#000000' : '#ffffff',
    '& fieldset': {
      borderColor: theme.palette.mode === 'light' ? '#d0d0d0' : '#4a4a4a',
    },
    '&:hover': {
      backgroundColor: theme.palette.mode === 'light' ? '#f0f0f0' : '#333333',
      '& fieldset': {
        borderColor: theme.palette.mode === 'light' ? '#b0b0b0' : '#5a5a5a',
      },
    },
    '&.Mui-focused': {
      backgroundColor: theme.palette.mode === 'light' ? '#ffffff' : '#2a2a2a',
      '& fieldset': {
        borderColor: theme.palette.primary.main,
      },
    },
  },
  '& .MuiInputBase-input': {
    color: theme.palette.mode === 'light' ? '#000000' : '#ffffff',
    '&::placeholder': {
      color: theme.palette.mode === 'light' ? '#666666' : '#999999',
      opacity: 1,
    },
  },
}));

interface Environment {
  id: string;
  name: string;
  description: string;
}

interface QueryResponse {
  id: string;
  query: string;
  response: string;
  citations: Array<{
    document_id: string;
    document_name: string;
    chunk_id?: string;
    text_excerpt: string;
  }>;
  metadata: {
    provider?: string;
    context_nodes?: number;
    context_chunks?: number;
    temperature?: number;
    relevant_nodes?: number;
    graph_concepts?: number;
    document_chunks?: number;
  };
  created_at: string;
}

interface ConversationExchange {
  id: string;
  query: string;
  response: string;
  timestamp: string;
  metadata?: QueryResponse['metadata'];
}

const QueryInterface: React.FC = () => {
  const theme = useTheme();
  const [environments, setEnvironments] = useState<Environment[]>([]);
  const [environmentId, setEnvironmentId] = useState<string>('');
  const [query, setQuery] = useState<string>('');
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  // Response is now handled as part of currentConversation
  const [queryHistory, setQueryHistory] = useState<QueryResponse[]>([]);
  const [historyLoading, setHistoryLoading] = useState<boolean>(false);
  const [currentConversation, setCurrentConversation] = useState<ConversationExchange[]>([]);
  const [selectedHistoryId, setSelectedHistoryId] = useState<string | null>(null);
  
  const inputRef = useRef<HTMLInputElement>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  
  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };
  
  useEffect(() => {
    scrollToBottom();
  }, [currentConversation]);

  useEffect(() => {
    fetchEnvironments();
  }, []);

  useEffect(() => {
    if (environmentId) {
      fetchQueryHistory();
    }
  }, [environmentId]);

  const fetchEnvironments = async () => {
    try {
      const res = await api.get('/api/v1/environments/');
      setEnvironments(res.data);
      if (res.data.length > 0 && !environmentId) {
        setEnvironmentId(res.data[0].id);
      }
    } catch (err) {
      console.error('Failed to fetch environments:', err);
    }
  };

  const fetchQueryHistory = async () => {
    if (!environmentId) return;
    
    setHistoryLoading(true);
    try {
      const res = await api.get(`/api/v1/query/history?environment_id=${environmentId}&limit=20`);
      setQueryHistory(res.data);
    } catch (err) {
      console.error('Failed to fetch query history:', err);
    } finally {
      setHistoryLoading(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    
    if (!query.trim() || !environmentId) {
      return;
    }

    setLoading(true);
    setError(null);

    try {
      const res = await api.post('/api/v1/query/', {
        query: query.trim(),
        environment_id: environmentId,
        include_graph_context: true,
        max_chunks: 10,
        include_conversation_history: true,
        conversation_window: 5
      });

      // Add to current conversation
      const newExchange = {
        id: res.data.id,
        query: query.trim(),
        response: res.data.response,
        timestamp: new Date().toISOString(),
        metadata: res.data.metadata
      };
      setCurrentConversation(prev => [...prev, newExchange]);
      
      // Clear input for next query
      setQuery('');
      
      // Refresh history
      fetchQueryHistory();
      
      // Focus back on input
      setTimeout(() => inputRef.current?.focus(), 100);
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to process query');
    } finally {
      setLoading(false);
    }
  };

  const loadHistoricalQuery = (historicalQuery: QueryResponse) => {
    setSelectedHistoryId(historicalQuery.id);
    setCurrentConversation([{
      id: historicalQuery.id,
      query: historicalQuery.query,
      response: historicalQuery.response,
      timestamp: historicalQuery.created_at,
      metadata: historicalQuery.metadata
    }]);
  };
  
  const clearConversation = () => {
    setCurrentConversation([]);
    setSelectedHistoryId(null);
    setQuery('');
    inputRef.current?.focus();
  };

  const processQueryConcepts = async (queryId: string, e?: React.MouseEvent) => {
    // Prevent triggering the card click event
    if (e) {
      e.stopPropagation();
    }
    
    try {
      const res = await api.post(`/api/v1/query/${queryId}/process-concepts`);
      
      if (res.data.concepts_extracted) {
        // Refresh history to show updated metadata
        fetchQueryHistory();
        
        // Show success message
        if (res.data.concepts_count !== undefined) {
          setError(''); // Clear any existing errors
          alert(`Successfully extracted ${res.data.concepts_count} concepts and ${res.data.relationships_count} relationships!`);
        }
      }
    } catch (err: any) {
      console.error('Failed to process concepts:', err);
      setError(err.response?.data?.detail || 'Failed to process concepts');
    }
  };

  const processAllUnprocessedQueries = async () => {
    const unprocessed = queryHistory.filter(q => !q.metadata?.concepts_extracted);
    
    if (unprocessed.length === 0) {
      alert('All conversations have already been processed!');
      return;
    }
    
    if (!window.confirm(`Process ${unprocessed.length} unprocessed conversations? This may take a moment.`)) {
      return;
    }
    
    setLoading(true);
    let successCount = 0;
    let totalConcepts = 0;
    let totalRelationships = 0;
    
    try {
      for (const query of unprocessed) {
        try {
          const res = await api.post(`/api/v1/query/${query.id}/process-concepts`);
          if (res.data.concepts_count !== undefined) {
            successCount++;
            totalConcepts += res.data.concepts_count;
            totalRelationships += res.data.relationships_count;
          }
        } catch (err) {
          console.error(`Failed to process query ${query.id}:`, err);
        }
      }
      
      // Refresh history to show updated metadata
      fetchQueryHistory();
      
      alert(`Successfully processed ${successCount} conversations!\nExtracted ${totalConcepts} concepts and ${totalRelationships} relationships.`);
    } finally {
      setLoading(false);
    }
  };

  return (
    <Container maxWidth={false} sx={{ 
      height: '100vh', 
      display: 'flex', 
      flexDirection: 'column', 
      py: 2,
      backgroundColor: theme.palette.mode === 'light' ? '#f5f5f5' : '#0d0d0d',
    }}>
      {/* Header */}
      <Box sx={{ mb: 3 }}>
        <Box display="flex" alignItems="center" gap={2} mb={2}>
          <Avatar sx={{ bgcolor: theme.palette.primary.main, width: 48, height: 48 }}>
            <PsychologyIcon />
          </Avatar>
          <Box flex={1}>
            <Typography variant="h4" sx={{ fontWeight: 600, background: `linear-gradient(45deg, ${theme.palette.primary.main}, ${theme.palette.secondary.main})`, backgroundClip: 'text', WebkitBackgroundClip: 'text', WebkitTextFillColor: 'transparent' }}>
              Knowledge Assistant
            </Typography>
            <Typography variant="body2" color="text.secondary">
              Ask questions about your documents and knowledge graph
            </Typography>
          </Box>
          <FormControl size="small" sx={{ minWidth: 250 }}>
            <InputLabel>Environment</InputLabel>
            <Select
              value={environmentId}
              label="Environment"
              onChange={(e) => setEnvironmentId(e.target.value)}
              sx={{ borderRadius: 2 }}
            >
              {environments.map((env) => (
                <MenuItem key={env.id} value={env.id}>
                  <Stack direction="row" alignItems="center" spacing={1}>
                    <AutoAwesomeIcon sx={{ fontSize: 16 }} />
                    <span>{env.name}</span>
                  </Stack>
                </MenuItem>
              ))}
            </Select>
          </FormControl>
        </Box>
      </Box>
      {/* Main Content Area */}
      <Box display="flex" gap={2} flex={1} sx={{ minHeight: 0 }}>
        {/* Chat Area */}
        <Box flex={1} display="flex" flexDirection="column">
          {/* Conversation Display */}
          <StyledPaper
            sx={{
              flex: 1,
              mb: 2,
              p: 3,
              overflowY: 'auto',
              display: 'flex',
              flexDirection: 'column',
              backgroundColor: theme.palette.mode === 'light' ? '#ffffff' : '#1a1a1a',
              border: `1px solid ${theme.palette.mode === 'light' ? '#e0e0e0' : '#333333'}`,
            }}
          >
            {currentConversation.length === 0 ? (
              <Box
                sx={{
                  flex: 1,
                  display: 'flex',
                  flexDirection: 'column',
                  alignItems: 'center',
                  justifyContent: 'center',
                  textAlign: 'center',
                  py: 8,
                }}
              >
                <LightbulbIcon sx={{ fontSize: 64, color: 'text.secondary', mb: 2 }} />
                <Typography variant="h5" color="text.secondary" gutterBottom>
                  Ready to explore your knowledge?
                </Typography>
                <Typography variant="body1" color="text.secondary" sx={{ mb: 4, maxWidth: 600 }}>
                  Ask questions about your documents, explore connections in your knowledge graph,
                  or discover insights from your data.
                </Typography>
                <Stack direction="row" spacing={2} flexWrap="wrap" justifyContent="center">
                  {[
                    "What are the main topics in my documents?",
                    "Show me connections between concepts",
                    "Summarize the key findings",
                  ].map((suggestion) => (
                    <Chip
                      key={suggestion}
                      label={suggestion}
                      onClick={() => setQuery(suggestion)}
                      sx={{
                        cursor: 'pointer',
                        '&:hover': {
                          transform: 'scale(1.05)',
                          boxShadow: 2,
                        },
                        transition: 'all 0.2s',
                      }}
                    />
                  ))}
                </Stack>
              </Box>
            ) : (
              <Box sx={{ flex: 1 }}>
                {currentConversation.map((exchange) => (
                  <Fade in key={exchange.id} timeout={300}>
                    <Box>
                      {/* User Message */}
                      <MessageBubble isUser>
                        <Avatar sx={{ bgcolor: theme.palette.primary.main }}>
                          <PersonIcon />
                        </Avatar>
                        <MessageContent isUser>
                          <Typography variant="body1">{exchange.query}</Typography>
                        </MessageContent>
                      </MessageBubble>
                      
                      {/* Assistant Message */}
                      <MessageBubble>
                        <Avatar sx={{ bgcolor: theme.palette.secondary.main }}>
                          <SmartToyIcon />
                        </Avatar>
                        <Box flex={1}>
                          <MessageContent>
                            <Typography variant="body1" sx={{ whiteSpace: 'pre-wrap' }}>
                              {exchange.response}
                            </Typography>
                            
                            {/* Metadata */}
                            {exchange.metadata && (
                              <Box sx={{ mt: 2, pt: 2, borderTop: 1, borderColor: 'divider' }}>
                                <Stack direction="row" spacing={1} flexWrap="wrap">
                                  {exchange.metadata.context_nodes !== undefined && (
                                    <Chip
                                      size="small"
                                      label={`${exchange.metadata.context_nodes} nodes`}
                                      variant="outlined"
                                      sx={{ opacity: 0.8 }}
                                    />
                                  )}
                                  {exchange.metadata.context_chunks !== undefined && (
                                    <Chip
                                      size="small"
                                      label={`${exchange.metadata.context_chunks} chunks`}
                                      variant="outlined"
                                      sx={{ opacity: 0.8 }}
                                    />
                                  )}
                                </Stack>
                              </Box>
                            )}
                          </MessageContent>
                        </Box>
                      </MessageBubble>
                    </Box>
                  </Fade>
                ))}
                <div ref={messagesEndRef} />
              </Box>
            )}
          </StyledPaper>
          {/* Input Area */}
          <StyledPaper sx={{ p: 2 }}>
            <Box component="form" onSubmit={handleSubmit}>
              <Box display="flex" gap={2} alignItems="flex-end">
                <StyledTextField
                  fullWidth
                  multiline
                  maxRows={4}
                  placeholder={environmentId ? "What would you like to know?" : "Please select an environment first..."}
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  disabled={loading || !environmentId}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' && !e.shiftKey) {
                      e.preventDefault();
                      handleSubmit(e as any);
                    }
                  }}
                  inputRef={inputRef}
                  InputProps={{
                    endAdornment: (
                      <IconButton
                        type="submit"
                        color="primary"
                        disabled={!query.trim() || !environmentId || loading}
                        sx={{
                          bgcolor: theme.palette.primary.main,
                          color: 'white',
                          '&:hover': {
                            bgcolor: theme.palette.primary.dark,
                          },
                          '&.Mui-disabled': {
                            bgcolor: theme.palette.action.disabledBackground,
                          },
                        }}
                      >
                        {loading ? <CircularProgress size={24} color="inherit" /> : <SendIcon />}
                      </IconButton>
                    ),
                  }}
                />
                {currentConversation.length > 0 && (
                  <Tooltip title="Clear conversation">
                    <IconButton onClick={clearConversation} size="small">
                      <ClearIcon />
                    </IconButton>
                  </Tooltip>
                )}
              </Box>
            </Box>
          </StyledPaper>
          
          {/* Error Display */}
          {error && (
            <Grow in>
              <Alert 
                severity="error" 
                sx={{ mt: 2, borderRadius: 2 }} 
                onClose={() => setError(null)}
              >
                {error}
              </Alert>
            </Grow>
          )}
        </Box>
        
        {/* History Sidebar */}
        <StyledPaper
          sx={{
            width: 320,
            p: 2,
            overflowY: 'auto',
            display: 'flex',
            flexDirection: 'column',
          }}
        >
          <Box display="flex" alignItems="center" gap={1} mb={2}>
            <HistoryIcon color="action" />
            <Typography variant="h6" flex={1}>
              Recent Conversations
            </Typography>
            <Typography variant="caption" color="text.secondary">
              {queryHistory.length} total
            </Typography>
          </Box>
          
          {queryHistory.some(q => !q.metadata?.concepts_extracted) && (
            <Button
              size="small"
              variant="outlined"
              startIcon={<AutoAwesomeIcon />}
              onClick={processAllUnprocessedQueries}
              disabled={loading}
              sx={{ mb: 2 }}
              fullWidth
            >
              Process All Untracked ({queryHistory.filter(q => !q.metadata?.concepts_extracted).length})
            </Button>
          )}
          
          <Divider sx={{ mb: 2 }} />
          
          {historyLoading ? (
            <Stack spacing={1}>
              {[1, 2, 3].map((i) => (
                <Skeleton key={i} variant="rounded" height={80} />
              ))}
            </Stack>
          ) : queryHistory.length > 0 ? (
            <Stack spacing={1}>
              {queryHistory.map((item) => (
                <HistoryItem
                  key={item.id}
                  active={selectedHistoryId === item.id}
                  onClick={() => loadHistoricalQuery(item)}
                >
                  <CardContent sx={{ py: 1.5, px: 2 }}>
                    <Box display="flex" alignItems="start" gap={1}>
                      <AccessTimeIcon sx={{ fontSize: 16, color: 'text.secondary', mt: 0.5 }} />
                      <Box flex={1}>
                        <Typography 
                          variant="body2" 
                          sx={{
                            fontWeight: selectedHistoryId === item.id ? 600 : 400,
                            overflow: 'hidden',
                            textOverflow: 'ellipsis',
                            display: '-webkit-box',
                            WebkitLineClamp: 2,
                            WebkitBoxOrient: 'vertical',
                            lineHeight: 1.4,
                          }}
                        >
                          {item.query}
                        </Typography>
                        <Typography variant="caption" color="text.secondary" sx={{ mt: 0.5, display: 'block' }}>
                          {new Date(item.created_at).toLocaleString()}
                        </Typography>
                        {item.metadata && (
                          <Stack direction="row" spacing={0.5} sx={{ mt: 1 }} alignItems="center">
                            <Chip
                              label={`${item.metadata.context_nodes || 0} nodes`}
                              size="small"
                              sx={{ fontSize: '0.65rem', height: 18 }}
                            />
                            <Chip
                              label={`${item.metadata.context_chunks || 0} chunks`}
                              size="small"
                              sx={{ fontSize: '0.65rem', height: 18 }}
                            />
                            {item.metadata.concepts_extracted ? (
                              <Tooltip title={`${item.metadata.concepts_count || 0} concepts extracted`}>
                                <CheckCircleIcon 
                                  sx={{ 
                                    fontSize: 16, 
                                    color: 'success.main',
                                    ml: 0.5
                                  }} 
                                />
                              </Tooltip>
                            ) : (
                              <Tooltip title="Extract concepts to knowledge graph">
                                <IconButton
                                  size="small"
                                  onClick={(e) => processQueryConcepts(item.id, e)}
                                  sx={{ 
                                    p: 0.25,
                                    ml: 0.5,
                                    '&:hover': {
                                      color: 'primary.main'
                                    }
                                  }}
                                >
                                  <AddCircleIcon sx={{ fontSize: 16 }} />
                                </IconButton>
                              </Tooltip>
                            )}
                          </Stack>
                        )}
                      </Box>
                    </Box>
                  </CardContent>
                </HistoryItem>
              ))}
            </Stack>
          ) : (
            <Box
              sx={{
                flex: 1,
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                textAlign: 'center',
                py: 4,
              }}
            >
              <Typography variant="body2" color="text.secondary">
                {environmentId ? 'No conversations yet' : 'Select an environment to see history'}
              </Typography>
            </Box>
          )}
        </StyledPaper>
      </Box>
    </Container>
  );
};

export default QueryInterface;