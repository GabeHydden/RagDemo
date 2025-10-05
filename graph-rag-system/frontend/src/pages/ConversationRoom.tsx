import React, { useState, useEffect, useRef } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import {
  Box,
  Paper,
  TextField,
  Button,
  Typography,
  Avatar,
  Chip,
  IconButton,
  Divider,
  List,
  ListItem,
  ListItemAvatar,
  ListItemText,
  CircularProgress,
  Alert,
  Tooltip,
  Badge,
} from '@mui/material';
import {
  Send as SendIcon,
  ArrowBack as ArrowBackIcon,
  PersonAdd as PersonAddIcon,
  Circle as CircleIcon,
} from '@mui/icons-material';
import { styled } from '@mui/material/styles';
import api from '../config/api';
import { useWebSocket } from '../services/websocket';

const ChatContainer = styled(Box)({
  display: 'flex',
  flexDirection: 'column',
  height: 'calc(100vh - 100px)',
  maxHeight: '800px',
});

const MessagesContainer = styled(Box)({
  flex: 1,
  overflowY: 'auto',
  padding: '20px',
  display: 'flex',
  flexDirection: 'column',
  gap: '16px',
});

const MessageBubble = styled(Box, {
  shouldForwardProp: (prop) => prop !== 'isUser' && prop !== 'isAI',
})<{ isUser?: boolean; isAI?: boolean }>(({ theme, isUser, isAI }) => ({
  maxWidth: '70%',
  padding: '12px 16px',
  borderRadius: '16px',
  alignSelf: isUser ? 'flex-end' : 'flex-start',
  backgroundColor: isUser
    ? theme.palette.primary.main
    : isAI
    ? theme.palette.secondary.light
    : theme.palette.grey[200],
  color: isUser ? theme.palette.primary.contrastText : theme.palette.text.primary,
  wordBreak: 'break-word',
}));

const InputContainer = styled(Box)({
  padding: '16px',
  borderTop: '1px solid #e0e0e0',
  display: 'flex',
  gap: '12px',
  alignItems: 'flex-end',
});

const SidePanel = styled(Paper)({
  width: '280px',
  padding: '16px',
  overflowY: 'auto',
});

interface Message {
  id: string;
  conversation_id: string;
  user_id: string | null;
  username: string | null;
  message_type: 'user' | 'ai' | 'system';
  content: string;
  metadata: any;
  created_at: string;
}

interface ConversationMember {
  user_id: string;
  username: string;
  role: string;
  is_online: boolean;
}

interface Conversation {
  id: string;
  name: string;
  environment_id: string;
  owner_id: string;
  members: ConversationMember[];
  is_active: boolean;
}

const ConversationRoom: React.FC = () => {
  const { conversationId } = useParams<{ conversationId: string }>();
  const navigate = useNavigate();
  const [conversation, setConversation] = useState<Conversation | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [inputMessage, setInputMessage] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [typingUsers, setTypingUsers] = useState<Set<string>>(new Set());
  const [onlineUsers, setOnlineUsers] = useState<Set<string>>(new Set());
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const typingTimeoutRef = useRef<NodeJS.Timeout>();

  const token = localStorage.getItem('token') || '';

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages]);

  const { isConnected, sendMessage, sendTyping } = useWebSocket({
    conversationId: conversationId || '',
    token,
    onMessage: (msg) => {
      if (msg.data) {
        setMessages((prev) => [...prev, msg.data as Message]);
      }
    },
    onAIResponse: (msg) => {
      if (msg.data) {
        setMessages((prev) => [...prev, msg.data as Message]);
      }
    },
    onPresence: (msg) => {
      if (msg.status === 'online' && msg.user_id) {
        setOnlineUsers((prev) => new Set([...prev, msg.user_id!]));
      } else if (msg.status === 'offline' && msg.user_id) {
        setOnlineUsers((prev) => {
          const newSet = new Set(prev);
          newSet.delete(msg.user_id!);
          return newSet;
        });
      }
    },
    onTyping: (msg) => {
      if (!msg.user_id || !msg.username) return;

      if (msg.is_typing) {
        setTypingUsers((prev) => new Set([...prev, msg.username!]));
      } else {
        setTypingUsers((prev) => {
          const newSet = new Set(prev);
          newSet.delete(msg.username!);
          return newSet;
        });
      }
    },
    onConnect: () => {
      console.log('Connected to conversation');
    },
    onDisconnect: () => {
      console.log('Disconnected from conversation');
    },
  });

  useEffect(() => {
    fetchConversation();
  }, [conversationId]);

  const fetchConversation = async () => {
    try {
      setLoading(true);
      const response = await api.get(`/api/v1/conversations/${conversationId}`);
      setConversation(response.data.conversation);
      setMessages(response.data.recent_messages || []);
      
      const online = new Set(
        response.data.conversation.members
          .filter((m: ConversationMember) => m.is_online)
          .map((m: ConversationMember) => m.user_id)
      );
      setOnlineUsers(online);
      
      setError('');
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to load conversation');
      console.error('Error fetching conversation:', err);
    } finally {
      setLoading(false);
    }
  };

  const handleSendMessage = () => {
    if (!inputMessage.trim()) return;

    sendMessage(inputMessage);
    setInputMessage('');
    
    if (typingTimeoutRef.current) {
      clearTimeout(typingTimeoutRef.current);
    }
    sendTyping(false);
  };

  const handleInputChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    setInputMessage(e.target.value);

    if (typingTimeoutRef.current) {
      clearTimeout(typingTimeoutRef.current);
    } else {
      sendTyping(true);
    }

    typingTimeoutRef.current = setTimeout(() => {
      sendTyping(false);
      typingTimeoutRef.current = undefined;
    }, 2000);
  };

  const handleKeyPress = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSendMessage();
    }
  };

  if (loading) {
    return (
      <Box display="flex" justifyContent="center" alignItems="center" minHeight="400px">
        <CircularProgress />
      </Box>
    );
  }

  if (error) {
    return (
      <Box p={3}>
        <Alert severity="error">{error}</Alert>
        <Button onClick={() => navigate('/conversations')} sx={{ mt: 2 }}>
          Back to Conversations
        </Button>
      </Box>
    );
  }

  if (!conversation) {
    return (
      <Box p={3}>
        <Alert severity="warning">Conversation not found</Alert>
      </Box>
    );
  }

  return (
    <Box display="flex" gap={2} p={3}>
      <Box flex={1}>
        <Paper sx={{ mb: 2, p: 2 }}>
          <Box display="flex" alignItems="center" justifyContent="space-between">
            <Box display="flex" alignItems="center" gap={2}>
              <IconButton onClick={() => navigate('/conversations')}>
                <ArrowBackIcon />
              </IconButton>
              <Box>
                <Typography variant="h6">{conversation.name}</Typography>
                <Box display="flex" gap={1} alignItems="center" mt={0.5}>
                  <Chip
                    icon={<CircleIcon sx={{ fontSize: 10 }} />}
                    label={isConnected ? 'Connected' : 'Disconnected'}
                    size="small"
                    color={isConnected ? 'success' : 'default'}
                  />
                  <Typography variant="caption" color="text.secondary">
                    {conversation.members.length} member{conversation.members.length !== 1 ? 's' : ''}
                  </Typography>
                </Box>
              </Box>
            </Box>
            <IconButton>
              <PersonAddIcon />
            </IconButton>
          </Box>
        </Paper>

        <Paper>
          <ChatContainer>
            <MessagesContainer>
              {messages.map((message) => (
                <Box
                  key={message.id}
                  display="flex"
                  flexDirection="column"
                  alignItems={message.message_type === 'user' && message.user_id ? 'flex-end' : 'flex-start'}
                >
                  {message.username && (
                    <Typography
                      variant="caption"
                      color="text.secondary"
                      sx={{ mb: 0.5, px: 2 }}
                    >
                      {message.username}
                    </Typography>
                  )}
                  <MessageBubble
                    isUser={message.message_type === 'user'}
                    isAI={message.message_type === 'ai'}
                  >
                    <Typography variant="body1">{message.content}</Typography>
                    {message.metadata?.citations && message.metadata.citations.length > 0 && (
                      <Typography variant="caption" sx={{ mt: 1, opacity: 0.8, display: 'block' }}>
                        Sources: {message.metadata.citations.length} citation(s)
                      </Typography>
                    )}
                  </MessageBubble>
                </Box>
              ))}
              {typingUsers.size > 0 && (
                <Typography variant="caption" color="text.secondary" sx={{ px: 2 }}>
                  {Array.from(typingUsers).join(', ')} {typingUsers.size === 1 ? 'is' : 'are'} typing...
                </Typography>
              )}
              <div ref={messagesEndRef} />
            </MessagesContainer>

            <InputContainer>
              <TextField
                fullWidth
                multiline
                maxRows={4}
                value={inputMessage}
                onChange={handleInputChange}
                onKeyPress={handleKeyPress}
                placeholder="Type your message... (Enter to send, Shift+Enter for new line)"
                disabled={!isConnected}
              />
              <Button
                variant="contained"
                endIcon={<SendIcon />}
                onClick={handleSendMessage}
                disabled={!inputMessage.trim() || !isConnected}
              >
                Send
              </Button>
            </InputContainer>
          </ChatContainer>
        </Paper>
      </Box>

      <SidePanel>
        <Typography variant="h6" gutterBottom>
          Members ({conversation.members.length})
        </Typography>
        <Divider sx={{ mb: 2 }} />
        <List>
          {conversation.members.map((member) => (
            <ListItem key={member.user_id} disablePadding>
              <ListItemAvatar>
                <Badge
                  overlap="circular"
                  anchorOrigin={{ vertical: 'bottom', horizontal: 'right' }}
                  variant="dot"
                  color={onlineUsers.has(member.user_id) ? 'success' : 'default'}
                >
                  <Avatar>{member.username[0].toUpperCase()}</Avatar>
                </Badge>
              </ListItemAvatar>
              <ListItemText
                primary={member.username}
                secondary={
                  <Chip
                    label={member.role}
                    size="small"
                    color={member.role === 'owner' ? 'primary' : 'default'}
                    sx={{ mt: 0.5 }}
                  />
                }
              />
            </ListItem>
          ))}
        </List>
      </SidePanel>
    </Box>
  );
};

export default ConversationRoom;
