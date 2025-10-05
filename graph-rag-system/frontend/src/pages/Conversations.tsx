import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Box,
  Paper,
  Typography,
  Button,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  TextField,
  List,
  ListItem,
  ListItemButton,
  ListItemText,
  ListItemAvatar,
  Avatar,
  Chip,
  IconButton,
  MenuItem,
  Select,
  FormControl,
  InputLabel,
  CircularProgress,
  Alert,
} from '@mui/material';
import {
  Add as AddIcon,
  Group as GroupIcon,
  Circle as CircleIcon,
} from '@mui/icons-material';
import api from '../config/api';

interface Environment {
  id: string;
  name: string;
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
  message_count: number;
  last_message_at?: string;
  created_at: string;
}

const Conversations: React.FC = () => {
  const navigate = useNavigate();
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [environments, setEnvironments] = useState<Environment[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [createDialogOpen, setCreateDialogOpen] = useState(false);
  const [newConversation, setNewConversation] = useState({
    name: '',
    environment_id: '',
  });

  useEffect(() => {
    fetchConversations();
    fetchEnvironments();
  }, []);

  const fetchConversations = async () => {
    try {
      setLoading(true);
      const response = await api.get('/api/v1/conversations/');
      setConversations(response.data);
      setError('');
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to load conversations');
      console.error('Error fetching conversations:', err);
    } finally {
      setLoading(false);
    }
  };

  const fetchEnvironments = async () => {
    try {
      const response = await api.get('/api/v1/environments/');
      setEnvironments(response.data);
    } catch (err: any) {
      console.error('Error fetching environments:', err);
    }
  };

  const handleCreateConversation = async () => {
    if (!newConversation.name.trim() || !newConversation.environment_id) {
      return;
    }

    try {
      const response = await api.post('/api/v1/conversations/', {
        name: newConversation.name,
        environment_id: newConversation.environment_id,
        member_user_ids: [],
      });

      setConversations([response.data, ...conversations]);
      setCreateDialogOpen(false);
      setNewConversation({ name: '', environment_id: '' });
      
      navigate(`/conversations/${response.data.id}`);
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to create conversation');
      console.error('Error creating conversation:', err);
    }
  };

  const formatDate = (dateString?: string) => {
    if (!dateString) return 'Never';
    const date = new Date(dateString);
    const now = new Date();
    const diffMs = now.getTime() - date.getTime();
    const diffMins = Math.floor(diffMs / 60000);
    const diffHours = Math.floor(diffMins / 60);
    const diffDays = Math.floor(diffHours / 24);

    if (diffMins < 1) return 'Just now';
    if (diffMins < 60) return `${diffMins}m ago`;
    if (diffHours < 24) return `${diffHours}h ago`;
    if (diffDays < 7) return `${diffDays}d ago`;
    return date.toLocaleDateString();
  };

  if (loading) {
    return (
      <Box display="flex" justifyContent="center" alignItems="center" minHeight="400px">
        <CircularProgress />
      </Box>
    );
  }

  return (
    <Box p={3}>
      <Box display="flex" justifyContent="space-between" alignItems="center" mb={3}>
        <Typography variant="h4">Conversations</Typography>
        <Button
          variant="contained"
          startIcon={<AddIcon />}
          onClick={() => setCreateDialogOpen(true)}
        >
          New Conversation
        </Button>
      </Box>

      {error && (
        <Alert severity="error" sx={{ mb: 2 }}>
          {error}
        </Alert>
      )}

      <Paper>
        {conversations.length === 0 ? (
          <Box p={4} textAlign="center">
            <GroupIcon sx={{ fontSize: 64, color: 'text.secondary', mb: 2 }} />
            <Typography variant="h6" color="text.secondary" gutterBottom>
              No conversations yet
            </Typography>
            <Typography variant="body2" color="text.secondary" mb={2}>
              Create a conversation to start collaborating with your party members
            </Typography>
            <Button
              variant="contained"
              startIcon={<AddIcon />}
              onClick={() => setCreateDialogOpen(true)}
            >
              Create Your First Conversation
            </Button>
          </Box>
        ) : (
          <List>
            {conversations.map((conversation, index) => (
              <React.Fragment key={conversation.id}>
                {index > 0 && <Box sx={{ borderTop: '1px solid #e0e0e0' }} />}
                <ListItem disablePadding>
                  <ListItemButton onClick={() => navigate(`/conversations/${conversation.id}`)}>
                    <ListItemAvatar>
                      <Avatar>
                        <GroupIcon />
                      </Avatar>
                    </ListItemAvatar>
                    <ListItemText
                      primary={
                        <Box display="flex" alignItems="center" gap={1}>
                          <Typography variant="subtitle1">{conversation.name}</Typography>
                          {conversation.is_active && (
                            <Chip
                              icon={<CircleIcon sx={{ fontSize: 10 }} />}
                              label="Active"
                              size="small"
                              color="success"
                            />
                          )}
                        </Box>
                      }
                      secondary={
                        <Box mt={0.5}>
                          <Typography variant="body2" color="text.secondary">
                            {conversation.members.length} member{conversation.members.length !== 1 ? 's' : ''} • {conversation.message_count} message{conversation.message_count !== 1 ? 's' : ''}
                          </Typography>
                          <Typography variant="caption" color="text.secondary">
                            Last activity: {formatDate(conversation.last_message_at)}
                          </Typography>
                        </Box>
                      }
                    />
                  </ListItemButton>
                </ListItem>
              </React.Fragment>
            ))}
          </List>
        )}
      </Paper>

      <Dialog open={createDialogOpen} onClose={() => setCreateDialogOpen(false)} maxWidth="sm" fullWidth>
        <DialogTitle>Create New Conversation</DialogTitle>
        <DialogContent>
          <TextField
            autoFocus
            margin="dense"
            label="Conversation Name"
            fullWidth
            value={newConversation.name}
            onChange={(e) => setNewConversation({ ...newConversation, name: e.target.value })}
            placeholder="e.g., Dragon's Lair Campaign - Session 1"
            sx={{ mb: 2 }}
          />
          <FormControl fullWidth>
            <InputLabel>Environment</InputLabel>
            <Select
              value={newConversation.environment_id}
              onChange={(e) => setNewConversation({ ...newConversation, environment_id: e.target.value })}
              label="Environment"
            >
              {environments.map((env) => (
                <MenuItem key={env.id} value={env.id}>
                  {env.name}
                </MenuItem>
              ))}
            </Select>
          </FormControl>
          <Typography variant="caption" color="text.secondary" sx={{ mt: 1, display: 'block' }}>
            The environment determines the AI's personality and knowledge base for this conversation.
          </Typography>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setCreateDialogOpen(false)}>Cancel</Button>
          <Button
            onClick={handleCreateConversation}
            variant="contained"
            disabled={!newConversation.name.trim() || !newConversation.environment_id}
          >
            Create
          </Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
};

export default Conversations;
